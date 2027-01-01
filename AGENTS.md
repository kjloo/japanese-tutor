# Japanese Freq Agents Guide

## Overview
A hybrid Python/Node.js Japanese word frequency analyzer with integrated
text-to-speech generation:
- **Server**: Python FastAPI backend with MeCab integration, Socket.IO
  progress channel, Anki (AnkiConnect) integration, LLM chat, and TTS.
- **Client**: React/Vite frontend in type-safe TypeScript (mint-green
  theme, CSS Modules).
- **Sidecars** (macOS-local, Apple Silicon MLX — NOT Docker):
  - `mlx_lm.server` on `:8080` — LLM chat (`make sidecar/run`)
  - `mlx_audio.server` on `:8081` — TTS voice clone/design
    (`make tts-sidecar/run`)

## Project Setup

### `make setup`
Prepares canonical shared data directories (`server/input/`, `server/output/`,
`data/voices/`) and installs server (`.direnv/python-3.13` venv) and client
(`node_modules`) dependencies as needed. It only creates missing paths; it
never moves or overwrites existing files. See the README for platform
prerequisites and Git LFS setup.

### Manual dependencies
```bash
direnv allow          # optionally load .env and activate Make's venv; never installs dependencies
make doctor           # report local and Docker readiness and optional feature setup
make hooks/install    # install the Git hook after setup and installing pre-commit
```

`make help` lists developer commands only. Targets prefixed with `_` are
internal prerequisites, not commands to run manually.

`make doctor` is read-only. Its Setup actions section separates minimal-run
requirements from per-feature instructions and names the Make commands and
`.env` variables involved. The closing Summary lists feature status under
each launch mode. Failed core or local requirements exit nonzero;
local-only failures do not block Docker mode. Optional feature configuration
and services not yet started are advisory.

## Running the Project

### Chat and TTS quickstart

On Apple Silicon, from the checkout, run `make sidecars/run` in one terminal.
In another, run `make server/run LLM_PROVIDER=mlx` for API only,
`make dev LLM_PROVIDER=mlx` for API + Vite, or
`make docker/run LLM_PROVIDER=mlx` for the bundled stack. Check
`/api/llm/status` and `/api/speech/status` on port 8000 for connectivity.
For Ollama/OpenRouter chat plus MLX audio or a Linux API using a remote Mac,
see the [README quickstart](README.md#quickstart-with-chat--tts).

### Choosing an LLM mode

After setup, use one of these local commands (substitute `make docker/run`
for `make dev` with Compose):

| Mode | Command | Prerequisite |
| --- | --- | --- |
| Word frequency only | `make dev LLM_PROVIDER=none` | None. Chat and TTS UI and APIs and speech recognition are disabled; mining stays available. |
| MLX | `make dev LLM_PROVIDER=mlx` | Start `make sidecar/run` on Apple Silicon. |
| Ollama | `make dev LLM_PROVIDER=ollama` | Start Ollama and run `ollama pull qwen3:8b` (or set `OLLAMA_MODEL` to a model you have). |
| OpenRouter | `make dev LLM_PROVIDER=openrouter` | Put `OPENROUTER_API_KEY` in `.env`. |

Set `LLM_PROVIDER` in `.env` to persist a selection. With no environment
or YAML selection, the app defaults to `none` without copying a config.
See the [README](README.md#choosing-an-llm-mode)
for model and endpoint overrides. Only TTS requires the MLX audio sidecar.

### Full stack
```bash
make dev          # attached, hot reload — MongoDB + Uvicorn + Vite
make run          # detached — same services, logs in logs/
make stop         # stop detached web processes and Compose
make processes    # list app, sidecar, and Compose processes for this project
make processes/stop # stop those project processes across checkouts
make docker/run   # bundled UI/API + MongoDB in Docker
make docker/stop  # stop Compose, keeping MongoDB data
```

In this repo, “native on Mac” means only the optional Apple Silicon MLX
sidecars. The API and UI share the same local workflow on macOS and Linux,
with MongoDB managed by Docker Compose.
See the [Apple Silicon setup](README.md#apple-silicon-mlx-setup) for TTS
and for configuring the API and LLM sidecar with `LLM_MODEL_NAME`.

### Individually
```bash
make server/run   # MongoDB + Uvicorn --reload on :8000
make client/run   # vite dev server on :5173 (proxies /api to :8000)
```

### Sidecars only
```bash
make sidecar/setup     # install optional MLX dependencies on Apple Silicon
make sidecars/run      # both MLX sidecars on :8080 and :8081, foreground
make sidecar/run       # mlx_lm.server :8080, foreground
make tts-sidecar/run   # mlx_audio.server :8081, foreground
make infra/up          # start MongoDB only and wait for health
```

### Cache cleanup
```bash
make clean          # server and client cleanup
make server/clean   # remove Python caches
```

## Lint / Format
```bash
make server/lint    # ruff --fix
make server/format  # black
make client/lint    # eslint --fix
make client/format  # prettier --write
make format         # both formatters
```

## Server Logging

Do not use raw `print()` statements. Import `logger` from
`app.module.logging_module` and use the appropriate level: `debug` for
diagnostics, `info` for significant normal events, `warning` for unexpected
but recoverable conditions, and `error` for failed operations.

## Gateway and Service Architecture

- Define a gateway ABC around the domain operations its services need, not
  around a vendor's transport API. Use provider-neutral dataclasses for
  structured data and domain errors for failures. Keep wire payloads, query
  syntax, encoding, and transport exceptions inside concrete adapters.
- Put one class in each snake_case file named after the class: for example,
  `AnkiGateway` in `anki_gateway.py` and `AnkiConnectGateway` in
  `anki_connect_gateway.py`.
- Wire the default adapter in `server/app/module/` and accept the gateway
  interface in service constructors. Keep application policy in the service.
  Put reusable in-memory fakes in `server/tests/fakes/` so unit and
  functional tests can substitute the gateway without patching HTTP or other
  transport. Test wire translation separately at the adapter.
- See [the Anki gateway](server/app/gateway/anki/) and the
  [gateway and service pattern](server/spec.md#gateway-and-service-pattern)
  in the server spec for the canonical example.

### Repository and data-access pattern

- Define a domain-specific repository ABC and return storage-neutral models
  or values, never MongoEngine documents or query sets. Keep documents, query
  syntax, and translation in the Mongo adapter.
- Wire default adapters in `server/app/module/repository_module.py` and use
  in-memory fakes from `server/tests/fakes/` for service tests. Keep a separate
  integration test for Mongo behavior.
- Voice profile metadata follows the same contract through `VoiceProfileGateway`,
  wired alongside its S3 media dependency in `gateway_module.py`. Generated
  session voices use a separate local TTL store because the speech sidecar
  needs a local WAV path, not durable profile metadata.

## Documentation Conventions
- **Specs describe current behavior only.** `spec.md` (root) covers the
  project, `server/spec.md` covers the API, `client/spec.md` covers the
  frontend. Update a spec in the same change that alters behavior.
- **Plans describe unimplemented work.** One file per unit of work at
  `plans/<kebab-case-slug>.md` with a `Status:` header
  (`proposed`/`in-progress`/`done`/`abandoned`). When a plan ships, roll
  durable behavior into the spec and delete the plan file. See
  `.agents/skills/specs-and-plans/SKILL.md`.

## Testing
- Run `make server/test` and `make client/test` to verify all tests
  pass before committing.
- Server tests live under `server/tests/`, split by type (see
  `server/tests/README.md`):
  - `unit/` mirrors `app/` one-to-one: `app/<path>/<name>.py` is tested by
    `tests/unit/<path>/test_<name>.py` (`make server/test/unit`, no Docker).
  - `functional/` exercises several modules together in-process, e.g. an
    API route through its service (`make server/test/functional`).
  - `integration/` runs against real infrastructure such as MongoDB in
    Docker (`make server/test/integration`).
- Client tests live in the `__tests__/` directory next to the file they
  test, named after it with a `.test.ts`/`.test.tsx` suffix
  (`src/App.tsx` -> `src/__tests__/App.test.tsx`,
  `src/api/generate.ts` -> `src/api/__tests__/generate.test.ts`). Full
  rules: `.claude/skills/node-client-helper/SKILL.md`.
- **Development requires that both server and client tests pass before
  committing.**
- The test targets do not run lint or formatting. Install the Git hook
  with `make hooks/install` to lint and format matching staged files.
  The hooks apply fixes where possible and block the commit if they
  change files or report errors. Review and re-stage fixes before retrying.
- PR CI runs the same pre-commit lint and format hooks on all matching
  tracked files, separately from the test jobs. Run `make quality`
  locally for the same checks.

## Workflow Constraints
- **Do not auto-commit or auto-push changes** unless explicitly
  instructed by the user.
- Stage changes with `git add` and present the diff for review before
  committing.
- Wait for explicit approval before running `git commit` or `git push`.

## Agent Operations (Devin)
- **Skills:** Repo skills under `.agents/skills/` and `.claude/skills/`
  are authoritative for how to work here — invoke `feature-workflow`
  before any server/client code change and `specs-and-plans` when
  writing or updating spec/plan docs.
- **Client work:** before writing or changing any code or test under
  `client/`, also invoke `node-client-helper`
  (`.claude/skills/node-client-helper/SKILL.md`). It holds the client
  structure and conventions, including where unit tests live and how
  they are named.
- **Feature workflow (mandatory):** write/update the plan doc → write
  tests first → implement → validate by running tests, lint and format
  through `make` targets only. See
  `.agents/skills/feature-workflow/SKILL.md`.
- **GitHub:** Use the `gh` CLI (already authenticated as the repo owner
  on the local Mac) for creating, editing and commenting on PRs. The
  Devin GitHub integration does not have PR write access to this repo.
- **Where to test:** MLX generation only runs on Apple Silicon. Real-
  audio checks and running the servers must happen on the local Mac
  checkout. Unit tests mock the models, so they run anywhere.
- **Use `make` targets:** Always lean on the project `Makefile` instead
  of invoking `python`, `pip`, `pytest`, `npm`, `uvicorn`, `ruff`, or
  `black` directly. Mappings: installs → `make server/setup` /
  `make client/setup`; tests → `make server/test` / `make client/test`;
  lint/format → `make server/lint` / `make server/format` /
  `make client/lint` / `make client/format`; servers → `make server/run`
  / `make client/run`; full stack → `make dev` / `make run`.
- **Python/pip:** Always use `make server/setup` to install or update
  dependencies in `.direnv/python-3.13`. Make targets use that environment
  even without direnv; when enabled, direnv also activates it in the shell.
  Do not install packages into the global Python or create throwaway venvs.
- **Test environment:** If FastAPI `TestClient` fails with
  `Client.__init__() got an unexpected keyword argument 'app'`, the
  command ran outside the repo venv — run `make server/setup` and use
  `make server/test`.
- **Minimize approval prompts:** Batch local-machine commands into as
  few invocations as possible, and clean up temporary files and
  worktrees in the same step.
- **Evidence over guesses:** Verify a fix with a measurement (e.g.
  same-seed before/after comparison) before keeping it. Remove changes
  that do not measurably help, especially ones that add complexity.
- The Workflow Constraints above (no auto-commit/push, stage and show
  the diff, wait for approval) still apply.
