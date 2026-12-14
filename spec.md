# Japanese Freq Project Specification

## Overview
Japanese Freq is a Japanese word-frequency analyzer: it parses subtitle and
video sources with MeCab, tracks known/unknown words (MongoDB ignore list +
Anki sync), restyles subtitles around new words, and offers LLM chat for
study help. It also includes a text-to-speech tab (Qwen3-TTS via MLX on
Apple Silicon) supporting voice cloning from a local dataset and voice
design from prompt descriptions, with MP3 output.

Startup defaults to `none`: word-frequency and mining features, with chat
and TTS disabled. To enable model features, select `mlx`, `ollama`, or
`openrouter` with `LLM_PROVIDER` (or YAML `llm.provider`). Startup rejects
unknown providers and validates the selected provider's settings. The three
chat providers use the same OpenAI-compatible client. Legacy flat provider
settings in YAML are rejected at startup with their replacement nested paths.

## Architecture
- **Server** (`server/`): FastAPI + python-socketio on `:8000`.
  Controllers (`app/controller/`) → forms (`app/form/`) → services
  (`app/service/<domain>/`) → gateways (`app/gateway/<domain>/`,
  provider pattern) → config (`app/module/config/`). See
  `server/spec.md` for the API surface.
- **Client** (`client/`): React 18 + TypeScript + Vite on `:5173`, CSS
  Modules, axios, Socket.IO client. Routes in `App.tsx`; mint-green
  theme. See `client/spec.md`.
- **Sidecars** (macOS-local, Apple Silicon MLX — not Dockerized):
  - `mlx_lm.server` on `:8080` — LLM chat provider
    (`mlx-community/Qwen3.5-9B-MLX-4bit`)
  - `mlx_audio.server` on `:8081` — TTS provider exposing
    `POST /v1/audio/speech`; clone model
    `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`, design model
    `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16`
- **Infra**: MongoDB via Docker Compose by default (`make infra/up`).
  `make dev` runs the API and Vite locally; `make docker/run` runs the API
  and bundled client in Docker. With `MONGO_MODE=native`, local launch
  targets check an already running MongoDB instead of invoking Compose.
  Both the probe and API read settings from the environment (including
  Make command-line assignments), then the root `.env`, then loopback
  and unauthenticated defaults. Blank host or port values use the
  loopback defaults.
  Neither mode starts or waits for the optional sidecars.
  The browser uses the app origin for API and Socket.IO connections.
  Every `make <component>/run`, test, and lint target runs the matching
  `<component>/setup` automatically when its dependencies are missing or
  out of date (stamp files under `.direnv/` and `client/node_modules/`).
  Local API launches and server tests also prepare the shared data paths
  independently of dependency freshness. `make doctor` checks setup without
  installing anything. Optional direnv loads `.env` and activates the server
  venv when available, without provisioning tools or packages.
  `make help` lists targets and native Mac, local, and Docker launch options.
- **TTS dataset**: `my_dataset/` at repo root (gitignored) — character
  wavs + `train.jsonl`. Generated MP3s land in `output/` and are
  served at `/api/speech/output/`.

## Contributing
Install the prerequisites in the README, run `make setup`, then
`make dev` for the full stack. All development rules live in
`AGENTS.md`; the canonical workflow is
`.agents/skills/feature-workflow/SKILL.md`, and client conventions
(including test location and naming) are in
`.claude/skills/node-client-helper/SKILL.md`.
