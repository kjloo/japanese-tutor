# Japanese Tutor Project Specification

## Overview
Japanese Tutor focuses exclusively on Japanese in the MVP. It analyzes plain text
and media subtitles with MeCab, tracks known/unknown words (MongoDB ignore list +
Anki sync), restyles subtitles around new words, and offers LLM chat for
study help. It also includes a text-to-speech tab (Qwen3-TTS via MLX on
Apple Silicon) supporting voice cloning from local voice profiles and voice
design from prompt descriptions, with MP3 output. Generate Voice can
suggest a one-time voice description from the text to speak using the
configured LLM.
Conversation Partner sessions pair a named generated voice or saved clone
with the name used in Japanese conversation. Generated partners use one
temporary reference voice per session, cloned for each spoken reply.
Saved clones require both English and Japanese names; recordings on
incomplete profiles are preserved for repair before use.
Learners can personalize Chat with pictures for themselves and each saved
clone. Both kinds of picture are stored locally and fit within 512 × 512 pixels.

`POST /api/speech/transcribe` transcribes recorded Japanese speech with a
local faster-whisper model. It is enabled by
`STT_PROVIDER=faster-whisper` (default `none`) when `LLM_PROVIDER` is not
`none`. Inference does not call the LLM provider, so it works while that
provider's server or model is unavailable.

Startup defaults to `none`: word-frequency and mining features, with chat,
TTS and speech recognition disabled. To enable model features, select
`mlx`, `ollama`, or `openrouter` with `LLM_PROVIDER` (or YAML `llm.provider`). Any of these
enables both Chat and TTS. Speech synthesis still needs the MLX audio sidecar;
voice profile editing and furigana do not. Startup rejects
unknown providers and validates the selected provider's settings. The three
chat providers use the same OpenAI-compatible client. Legacy flat provider
settings in YAML are rejected at startup with their replacement nested paths.

### Chat and Tutor

Chat pairs a spoken or typed Japanese Conversation Partner with a separate,
collapsible, text-only Tutor panel beside the conversation on desktop.
Learners can study any Partner reply while continuing to chat. Tutor quotes
the selected reply at the top, then shows Context, Sentence Breakdown,
Grammar, and Words, Slang & Expressions where available. Individual
sentences, grammar notes, and expressions appear in distinct boxed cards.
Audio playback and download belong to the conversation, not the lesson.
See the [client feature spec](client/spec.md#components) for interaction details.

## Architecture
- **Server** (`server/`): Python 3.13, FastAPI + python-socketio on `:8000`.
  Controllers (`app/controller/`) → forms (`app/form/`) → services
  (`app/service/<domain>/`) → gateways (`app/gateway/<domain>/`,
  provider pattern) → config (`app/module/config/`). See
  `server/spec.md` for the API surface.
- **Client** (`client/`): Node.js 24+ tooling, React 18 + TypeScript + Vite on `:5173`, CSS
  Modules, axios, Socket.IO client. Routes in `App.tsx`; mint-green
  theme. See `client/spec.md`.
- **Sidecars** (the only Mac-native services; Apple Silicon MLX, not Dockerized):
  - `mlx_lm.server` on `:8080` — provider for chat and voice descriptions.
    The API and `make sidecar/run` use `LLM_MODEL_NAME` to override
    `mlx-community/Qwen3.5-9B-MLX-4bit`.
  - `mlx_audio.server` on `:8081` — TTS provider exposing
    `POST /v1/audio/speech`; clone model
    `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`, design model
    `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16`
  `make sidecars/run` starts both sidecars in one foreground command;
  `make sidecar/run` and `make tts-sidecar/run` start them individually.
  In a second terminal, `make server/run LLM_PROVIDER=mlx`,
  `make dev LLM_PROVIDER=mlx`, or `make docker/run LLM_PROVIDER=mlx`
  enables both API features. `/api/llm/status` and `/api/speech/status`
  report provider connectivity, not whether inference will succeed.
- **Infra**: MongoDB runs via Docker Compose on macOS and Linux
  (`make infra/up`). The API and UI share the same workflow on both
  platforms: `make dev` runs the API and Vite locally; `make docker/run`
  runs the API and bundled client in Docker.
  Compose publishes the app on `127.0.0.1:8000` by default and MongoDB
  8.0.8 on `127.0.0.1:27017` by default. MongoDB uses a named volume;
  the app bind-mounts `server/input/`, `server/output/`, `dictionaries/`,
  `server/.ignorelist.json`, and `data/voices/`. Downloaded speech models are
  cached in a named volume.
  Neither mode starts or waits for the optional sidecars.
  The browser uses the app origin for API and Socket.IO connections.
  Every `make <component>/run`, test, and lint target runs the matching
  `<component>/setup` automatically when its dependencies are missing or
  out of date (stamp files under `.direnv/` and `client/node_modules/`).
  Local API launches and server tests also prepare the canonical shared
  data paths independently of dependency freshness. `make doctor` is
  read-only. It reports shared prerequisites and readiness for Docker and
  local development separately, including optional chat and TTS details
  such as voice profile write access. It then groups exact setup actions into
  minimal-run requirements and per-feature instructions with the relevant
  Make commands and `.env` variables. It ends with a checklist of launch
  mode and feature status (mining, Anki, each chat provider, TTS) for the
  selected `LLM_PROVIDER`, based on keys and default listening ports; custom
  server URLs are reported as unchecked for the corresponding launch mode,
  without requiring a local sidecar for that endpoint. Failed core or local
  requirements exit nonzero; local-only failures do not block Docker mode.
  `make processes` lists project-related app, sidecar, and Compose
  processes across checkouts; `make processes/stop` stops them.
  Optional direnv loads `.env` and activates the server
  venv when available, without provisioning tools or packages.
  `make help` lists developer-facing commands and omits internal targets
  (prefixed with `_`).
- **Data paths**: `server/input/`, `server/output/`, `dictionaries/`, and
  `server/.ignorelist.json` under the checkout root are canonical in both local and
  Docker modes. Compose mounts them at the same relative paths under
  `/server/`. `make setup` creates missing data paths (initializing
  `server/.ignorelist.json` from a legacy root `.ignorelist.json` when present)
  and never moves or overwrites existing files. On startup, when MongoDB has no
  `word_list` document yet, the server reads `server/.ignorelist.json` (falling
  back to a legacy root `.ignorelist.json` only if `server/.ignorelist.json` is
  missing) and persists any loaded words into MongoDB. Once a `word_list`
  document exists in MongoDB — including an intentionally cleared `[]` — startup
  reads MongoDB and does not re-import from disk.
- **Voice profiles**: each `VoiceProfile` has one or more `VoiceMood`s,
  and each mood has a required reference audio WAV and transcript.
  `data/voices/` at repo root (gitignored; `TTS_VOICES_DIR` or YAML
  `tts.voices_dir` overrides it) holds the local S3 objects: clone avatars
  and each mood's original and edited reference WAVs. MongoDB stores
  profile metadata and the keys that reference those objects. In Docker,
  Compose defaults the reference root to the host checkout's `data/voices/`
  when run from the checkout root. Set `DOCKER_TTS_REFERENCE_ROOT` in the
  shell or root `.env` if the sidecar sees the WAVs at another path.
  Generated TTS MP3s land in
  `server/output/tts/` and are served at `/api/speech/output/`. Mining outputs
  use separate source directories under `server/output/mine/`.

For an existing checkout, see the [migration guide](docs/migration-guide.md)
for backup, cutover, verification, and rollback of legacy files.

## Domains
Paths are relative to `server/app/` and `client/src/`.

| Domain | Server | Client | Depends on |
|--------|--------|--------|------------|
| Inputs and frequency analysis | `controller/{io,frequency}_controller.py`, `service/{frequency,io,subtitle}_service.py`, `model/content/`, `model/frequency/` | `components/MineMenu/`, `components/ProcessSettings/`, `components/WordCheckForm.tsx` | UniDic and JMDict in `dictionaries/` (Git LFS), FFmpeg |
| Video playback | `controller/video_controller.py`, `service/video_service.py` | `components/VideoPlayer/` | Media and subtitles in `server/input/` |
| Known words (ignore list) | `controller/word_controller.py`, `service/word_service.py`, `repository/word/` | Word Check only | MongoDB; AnkiConnect for sync |
| Anki | `controller/anki_controller.py`, `service/anki/`, `gateway/anki/`, `repository/anki/` | `components/AnkiCard/`, shared `components/AnkiExporter/` mounted in `components/TTS/` | AnkiConnect; MongoDB for source-specific card configs |
| Conversation Partner chat, Tutor lessons, and voice descriptions | `controller/llm_controller.py`, `service/llm/`, `gateway/llm/` | `components/Chat/`, `components/TTS/` | The selected LLM provider |
| Speech recognition | `controller/transcription_controller.py`, `service/speech/stt_service.py`, `gateway/speech/stt_*`, `gateway/speech/faster_whisper_provider.py` | `components/AudioRecorder/`, `api/speech/` | faster-whisper model (downloaded on first use) |
| Speech and voice profiles | `controller/{speech,voice_profile}_controller.py`, `service/speech/`, `gateway/speech/` | `components/TTS/` | `mlx_audio.server`; MongoDB and local S3 media under `data/voices/` |

One directory under `server/input/` represents one source. A `.txt` file takes
precedence; otherwise discovery requires `.srt` or `.vtt` subtitles
together with `.mp4`, `.mkv`, or `.mp3` media. Standalone subtitles
are not discovered. See the [README](README.md#vocabulary-mining-and-subtitles)
for examples.

TTS opens the Anki exporter for a generated clip. The saved TTS mapping
chooses the deck and note type and determines which draft suggestions to
prepare from the vocab word and sentence. The learner reviews the draft
and explicitly creates a note or selects an existing note to update.

Current limitations:
- In Mine's Video Player, **Create Anki Card** does not send a word from the
  video: the server creates a note from fixed sample values.
- Ignore-list sync and export have API endpoints and client API wrappers
  but no UI.
- Input sources are discovered once, when the API starts.
- The Japanese tutor sends the current text conversation with each turn.
  It does not save conversations across sessions.

The known-words data flow is described in
`docs/spec/WORD_LIST_IMPLEMENTATION.md`. Unimplemented work is tracked in
`plans/`.

## Contributing
Install the prerequisites in the README, run `make setup`, then
`make dev` for the full stack. All development rules live in
`AGENTS.md`; the canonical workflow is
`.agents/skills/feature-workflow/SKILL.md`, and client conventions
(including test location and naming) are in
`.claude/skills/node-client-helper/SKILL.md`.
