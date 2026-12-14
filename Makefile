.DEFAULT_GOAL := help

PYTHON ?= python3.13
VENV := $(CURDIR)/.direnv/python-3.13
MLX_VENV := $(CURDIR)/.direnv/mlx
MLX_HOST ?= 127.0.0.1
MONGO_MODE ?= compose
APP_USER ?= $(shell id -u):$(shell id -g)
NATIVE_MONGO_ENV = env MONGO_HOST="$${MONGO_HOST:-127.0.0.1}" MONGO_PORT="$${MONGO_PORT:-27017}" MONGO_USER="$${MONGO_USER-}" MONGO_PASSWORD="$${MONGO_PASSWORD-}"
UVICORN = $(if $(filter native,$(MONGO_MODE)),$(NATIVE_MONGO_ENV)) "$(VENV)/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app $(if $(wildcard .env),--env-file ../.env)
COMPOSE := docker compose
LOG_DIR := $(CURDIR)/logs

# Stamp files let run/test/lint targets bootstrap their own setup only when
# dependency inputs changed (or the venv/node_modules were removed).
SERVER_STAMP := $(VENV)/.setup-stamp
CLIENT_STAMP := client/node_modules/.setup-stamp
MLX_STAMP := $(MLX_VENV)/.setup-stamp

.PHONY: help setup doctor check-python check-node check-tools data/setup dev run stop infra/up build docker/build docker/run docker/stop docker/logs
.PHONY: server/setup server/ready server/ensure server/prepare server/serve server/run server/test server/test/unit server/test/functional server/test/integration server/lint server/format server/clean
.PHONY: client/setup client/ready client/ensure client/run client/test client/lint client/format client/clean
.PHONY: sidecar/setup sidecar/ready sidecar/check-platform sidecar/ensure sidecar/run tts-sidecar/run hooks/install quality format clean

help: ## 📖 Show commands plus the local/Docker quickstart
	@echo ""
	@echo "  Quickstart: Apple Silicon macOS, no Docker (see README for Homebrew prerequisites)"
	@echo "    1. direnv allow              optional: load .env and activate the venv"
	@echo "    2. make setup                prepare local data and install dependencies"
	@echo "    3. brew services start mongodb-community@8.0"
	@echo "    4. make dev MONGO_MODE=native LLM_PROVIDER=mlx"
	@echo "    In a separate terminal: make sidecar/run (chat); make tts-sidecar/run (optional TTS)."
	@echo "    UI: http://localhost:5173; API: http://localhost:8000."
	@echo "    Missing prerequisites? Run make doctor MONGO_MODE=native."
	@echo ""
	@echo "  Local API + UI with MongoDB in Docker (Linux or macOS): make dev"
	@echo ""
	@echo "  Run in Docker (bundled UI + API):"
	@echo "    make docker/run             http://localhost:8000"
	@echo "    make docker/logs            follow logs   make docker/stop   stop"
	@echo ""
	@awk '/^##@/ { printf "\n%s\n", substr($$0, 5); next } /^[a-zA-Z_\/.-]+:.*## / { split($$0, a, "## "); sub(/:.*/, "", a[1]); printf "  %-24s %s\n", a[1], a[2] }' Makefile

##@ 🚀 Getting started

setup: server/prepare client/ensure ## 📦 Prepare local data and install server/client dependencies as needed

doctor: ## 🩺 Check local tools and dependency environments; use MONGO_MODE=native for Docker-free dev
	@check() { if "$$2"; then printf 'OK   %s\n' "$$1"; else printf 'FIX  %s: %s\n' "$$1" "$$3"; fi; }; \
	python_ok() { $(MAKE) -s check-python >/dev/null 2>&1; }; \
	node_ok() { $(MAKE) -s check-node >/dev/null 2>&1; }; \
	server_ok() { $(MAKE) -s server/ready >/dev/null 2>&1; }; \
	client_ok() { $(MAKE) -s client/ready >/dev/null 2>&1; }; \
	mlx_ok() { $(MAKE) -s sidecar/ready >/dev/null 2>&1; }; \
	ffmpeg_ok() { command -v ffmpeg >/dev/null; }; \
	direnv_ok() { command -v direnv >/dev/null; }; \
	compose_ok() { $(COMPOSE) version >/dev/null 2>&1 && docker info >/dev/null 2>&1; }; \
	mongosh_ok() { command -v mongosh >/dev/null; }; \
	check 'Python 3.13' python_ok 'Install Python 3.13 (macOS: brew install python@3.13); put it on PATH or set PYTHON=/path/to/python3.13.'; \
	check 'Node.js 24+ and npm' node_ok 'Install Node.js 24 with npm and put both on PATH (see README).'; \
	check 'FFmpeg' ffmpeg_ok 'Install FFmpeg (macOS: brew install ffmpeg; Ubuntu: sudo apt install ffmpeg).'; \
	check 'direnv (optional)' direnv_ok 'Install direnv and enable its shell hook, then run direnv allow.'; \
	case "$(MONGO_MODE)" in \
		native) check 'mongosh' mongosh_ok 'Install MongoDB 8.0 and mongosh (see README).';; \
		compose) check 'Docker and Compose' compose_ok 'Install Docker with Compose and start the Docker daemon, or use MONGO_MODE=native.';; \
		*) echo 'FIX  MONGO_MODE: use compose or native.';; \
	esac; \
	check 'Server venv' server_ok 'Run make server/setup.'; \
	check 'Client node_modules' client_ok 'Run make client/setup.'; \
	if [ "$$(uname -s)/$$(uname -m)" = Darwin/arm64 ]; then \
		echo 'OK   Apple Silicon macOS'; \
		check 'Optional MLX venv' mlx_ok 'Run make sidecar/setup or make sidecar/run.'; \
	else \
		echo 'SKIP MLX: requires Apple Silicon macOS.'; \
	fi

check-python: ## Check for a Python 3.13 interpreter
	@$(PYTHON) -c 'import sys; sys.exit(sys.version_info[:2] != (3, 13))' 2>/dev/null || { \
		echo 'Install Python 3.13 or set PYTHON=/path/to/python3.13. See make doctor.' >&2; exit 1; }

check-node: ## Check for Node.js 24+ and npm
	@test "$$(node -p 'Number(process.versions.node.split(".")[0]) >= 24' 2>/dev/null)" = true && command -v npm >/dev/null || { \
		echo 'Install Node.js 24 with npm and put both on PATH. See make doctor.' >&2; exit 1; }

# Host binaries the local app needs at runtime (Docker images bundle their own).
check-tools: ## Check for FFmpeg, needed by the local API
	@command -v ffmpeg >/dev/null || { echo 'Install FFmpeg before running the app. See make doctor.' >&2; exit 1; }

data/setup: ## 📚 Check Git LFS dictionaries and prepare shared input/output
	@for archive in dictionaries/unidic-3.10.zip dictionaries/jmdict_english.zip; do \
		if [ "$$(head -c 2 "$$archive" 2>/dev/null)" != PK ]; then \
			echo "Missing dictionary: $$archive. Run git lfs install && git lfs pull." >&2; \
			exit 1; \
		fi; \
	done
	mkdir -p input output my_dataset
	@test -e .ignorelist.json || printf '[]\n' > .ignorelist.json

dev: server/prepare client/ensure check-tools ## 🔥 Run the local web stack with hot reload (Ctrl-C to stop the web processes)
	@$(MAKE) infra/up
	@$(MAKE) -j2 server/serve client/run

run: server/prepare client/ensure check-tools ## 🌙 Run the local web stack in the background (logs in logs/)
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
	@if [ "$(MONGO_MODE)" = compose ]; then $(COMPOSE) down; fi

##@ 🗄️  Infra & Docker

infra/up: ## 🗄️  Start MongoDB with Compose, or check your running server with MONGO_MODE=native
	@case "$(MONGO_MODE)" in \
		compose) $(COMPOSE) up -d --wait --wait-timeout 60 mongodb ;; \
		native) mongosh --quiet --host "$${MONGO_HOST:-127.0.0.1}" --port "$${MONGO_PORT:-27017}" \
			--eval 'db.adminCommand({ping: 1})' >/dev/null || { \
				echo 'Start native MongoDB and ensure mongosh is on PATH (macOS: brew services start mongodb-community@8.0).' >&2; exit 1; } ;; \
		*) echo 'MONGO_MODE must be compose or native.' >&2; exit 1 ;; \
	esac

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

venv_here = test -x "$(1)/bin/pip" && head -n 3 "$(1)/bin/pip" | grep -qF "$(1)/bin/python"

server/ready: ## Check whether the server venv is current
	@$(call venv_here,$(VENV)) && test -x "$(VENV)/bin/python" && test -x "$(VENV)/bin/uvicorn" \
		&& test -x "$(VENV)/bin/pytest" && test -x "$(VENV)/bin/ruff" && test -x "$(VENV)/bin/black" \
		&& test -f "$(SERVER_STAMP)" && ! test requirements.txt -nt "$(SERVER_STAMP)"

server/ensure: ## Install server dependencies only if missing or outdated
	@$(MAKE) -s server/ready >/dev/null 2>&1 || $(MAKE) server/setup

server/setup: check-python ## 🐍 Create the Python 3.13 environment and install server dependencies
	@if [ -d "$(VENV)" ] && ! { $(call venv_here,$(VENV)); }; then rm -rf "$(VENV)"; fi
	@rm -f "$(SERVER_STAMP)"
	$(PYTHON) -m venv "$(VENV)"
	"$(VENV)/bin/pip" install -r requirements.txt
	@touch "$(SERVER_STAMP)"

server/prepare: server/ensure ## Prepare data directories and links for the local API and tests
	@$(MAKE) data/setup
	@if [ -d server/input ] && [ ! -L server/input ] && ! [ input -ef server/input ]; then \
		if ! rmdir server/input 2>/dev/null; then \
			if ! rmdir input 2>/dev/null; then \
				echo "Both input/ and legacy server/input/ contain data. Consolidate media in input/, remove the empty server/input/, then rerun make server/prepare." >&2; \
				exit 1; \
			fi; \
			ln -s server/input input || exit 1; \
		fi; \
	fi
	@for path in input output dictionaries .ignorelist.json; do \
		[ -e "server/$$path" ] || [ -L "server/$$path" ] || ln -s "../$$path" "server/$$path" || exit 1; \
	done

server/run: server/prepare check-tools ## ⚡ Run the local API with MongoDB and hot reload on :8000
	@$(MAKE) infra/up
	@$(MAKE) server/serve

server/serve: ## Run the prepared local API without checking or starting MongoDB
	cd server && $(UVICORN)

server/test: server/prepare ## 🧪 Run all server tests (integration needs Docker); ARGS=... passes pytest args
	cd server && "$(VENV)/bin/pytest" -vv $(ARGS)

server/test/unit: server/prepare ## 🧪 Run server unit tests (one test file per app/ file, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/unit $(ARGS)

server/test/functional: server/prepare ## 🧪 Run server functional tests (several modules together, no Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/functional $(ARGS)

server/test/integration: server/prepare ## 🧪 Run server integration tests (real MongoDB, needs Docker)
	cd server && "$(VENV)/bin/pytest" -vv tests/integration $(ARGS)

server/lint: server/ensure ## 🔍 Lint and auto-fix server code (Ruff)
	cd server && PATH="$(VENV)/bin:$$PATH" ruff check . --fix

server/format: server/ensure ## 🧹 Format server code (Black)
	cd server && "$(VENV)/bin/black" .

server/clean: ## 🗑️  Remove server test caches
	find server/app server/tests -type d -name "__pycache__" -prune -exec rm -rf {} +
	rm -rf server/.pytest_cache server/.ruff_cache

##@ 🎨 Client

client/ready: ## Check whether the locked client dependencies are current
	@test -x client/node_modules/.bin/vite && test -x client/node_modules/.bin/vitest \
		&& test -x client/node_modules/.bin/eslint && test -x client/node_modules/.bin/prettier \
		&& test -f "$(CLIENT_STAMP)" && ! test client/package-lock.json -nt "$(CLIENT_STAMP)" \
		&& ! test client/package.json -nt "$(CLIENT_STAMP)"

client/ensure: check-node ## Install client dependencies only if missing or outdated
	@$(MAKE) -s client/ready >/dev/null 2>&1 || $(MAKE) client/setup

client/setup: check-node ## 📦 Install locked client dependencies
	cd client && npm ci
	@touch "$(CLIENT_STAMP)"

client/run: client/ensure ## ⚡ Run the local Vite client at http://localhost:5173
	cd client && npm run dev

client/test: client/ensure ## 🧪 Run client tests
	cd client && npm test

client/lint: client/ensure ## 🔍 Lint and auto-fix client code (ESLint)
	cd client && npm run lint

client/format: client/ensure ## 🧹 Format client code (Prettier)
	cd client && npm run format

client/clean: ## 🗑️  Remove client dependencies and build output
	rm -rf client/node_modules client/dist

##@ 🧠 MLX sidecars (Apple Silicon only)

sidecar/ready: ## Check whether the shared MLX venv is current
	@$(call venv_here,$(MLX_VENV)) && test -x "$(MLX_VENV)/bin/python" && test -x "$(MLX_VENV)/bin/mlx_lm.server" \
		&& test -x "$(MLX_VENV)/bin/mlx_audio.server" && test -f "$(MLX_STAMP)" \
		&& ! test requirements-mlx.txt -nt "$(MLX_STAMP)"

sidecar/check-platform: ## Check that this shell is running natively on Apple Silicon macOS
	@test "$$(uname -s)/$$(uname -m)" = Darwin/arm64 || { echo "MLX sidecars require an arm64 shell on Apple Silicon macOS." >&2; exit 1; }

sidecar/ensure: sidecar/check-platform ## Install optional MLX dependencies only if missing or outdated
	@$(MAKE) -s sidecar/ready >/dev/null 2>&1 || $(MAKE) sidecar/setup

sidecar/setup: sidecar/check-platform check-python ## 🧠 Install optional MLX sidecars (Apple Silicon macOS only)
	@if [ -d "$(MLX_VENV)" ] && ! { $(call venv_here,$(MLX_VENV)); }; then rm -rf "$(MLX_VENV)"; fi
	@rm -f "$(MLX_STAMP)"
	$(PYTHON) -m venv "$(MLX_VENV)"
	"$(MLX_VENV)/bin/pip" install -r requirements-mlx.txt
	@touch "$(MLX_STAMP)"

sidecar/run: sidecar/ensure ## 💬 Run the optional MLX chat sidecar on :8080 (foreground)
	"$(MLX_VENV)/bin/mlx_lm.server" --model mlx-community/Qwen3.5-9B-MLX-4bit --host "$(MLX_HOST)"

tts-sidecar/run: sidecar/ensure ## 🔊 Run the optional MLX speech sidecar on :8081 (foreground)
	"$(MLX_VENV)/bin/mlx_audio.server" --host "$(MLX_HOST)" --port 8081

##@ 🧰 Quality & misc

hooks/install: ## 🪝 Install the Git pre-commit hook after make setup
	pre-commit install

quality: ## ✅ Run all pre-commit linting and formatting hooks
	pre-commit run --all-files

format: server/format client/format ## 🧹 Format server and client code

clean: server/clean client/clean ## 🗑️  Remove test caches, client dependencies and build output
