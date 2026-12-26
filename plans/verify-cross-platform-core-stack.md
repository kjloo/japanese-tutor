# Plan: Verify the core stack across macOS, Linux, and Docker architectures

- **Status:** proposed
- **Created:** 2026-12-04

## Problem and scope

The current Makefile starts MongoDB alone for local infrastructure; MLX
sidecars are not dependencies of `make dev` or `make docker/run`. Compose
bundles the UI/API and runs MongoDB separately. Its base image tags publish
Linux amd64 and arm64 variants, but the manifests don't prove the application
build, imports, data permissions, and mining work on each platform. Keep the
MLX sidecars macOS-local and out of core startup. Treat failures in the
matrix as gaps to reproduce before changing the stack.
Use the explicit word-frequency-only mode introduced in
[#49](https://github.com/kjloo/japanese-tutor/pull/49) for every core smoke
test. #49 was verified on Linux; macOS and arm64 Compose remain unverified.
Verify live Ollama inference separately from the core stack.

## Implementation (small to verify; size any fixes after reproduction)

1. Smoke-test fresh checkouts on Linux and Apple Silicon macOS, without
   MLX, Anki, or provider credentials, using `LLM_PROVIDER=none`. Document
   supported OS, architecture, Docker and runtime prerequisites; include
   Intel macOS if a host is available, or explicitly mark it unverified.
2. Build and run the Compose app on Linux amd64 and arm64 (Apple Silicon
   Docker Desktop can cover the latter). Record actual image/engine
   architecture and distinguish native and emulated runs. Use the same
   `Dockerfile` on both; investigate native dependency failures in
   `requirements.txt`, and bind-mount or port issues in `docker-compose.yml`
   and the `Makefile`, only if reproduced.
3. Verify `make help` documents public commands and omits internal targets
   on both platforms.
4. Start Ollama on the host and run `ollama pull qwen3:8b`. Follow the README
   to request a Chat reply first with `make dev LLM_PROVIDER=ollama` and
   then with `make docker/run LLM_PROVIDER=ollama`. Verify the container can
   reach the host service; do not expose Ollama publicly.

## Acceptance

- From each clean checkout, run the README local quickstart with
  `LLM_PROVIDER=none`. The UI loads and its API proxy and Socket.IO path
  work. Mine a small Japanese text or video/subtitle sample; confirm an
  export and persistent known words after a restart. Repeat the smoke
  check using the independent API/UI/Mongo targets with the API in
  `none` mode.
- The README Docker quickstart with `LLM_PROVIDER=none` builds, starts,
  and mines the same sample on both image architectures, with no host
  Python/Node installation required. Output is host-writable and a
  stop/start retains MongoDB data.
- In Ollama mode, get a real Chat reply locally and from Compose with the
  same host-run Ollama model. Record the host OS and model tag.
- On a supported development host, run the server and client suites and
  pre-commit checks. Verify every public Make target has a grouped one-line
  description and record any remaining unverified platform in the README.
