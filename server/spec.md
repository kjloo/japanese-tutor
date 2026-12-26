# Japanese Freq API Specification

## Overview
The Japanese Freq API is a FastAPI-based service for analyzing Japanese word
frequency in subtitle/text sources, with Anki integration and LLM chat support.
Real-time progress and interactive word checks are delivered over Socket.IO
(python-socketio ASGI), mounted on the same port as the REST API.

## Purpose
Expose an HTTP API + Socket.IO channel for the React client to list input
sources, run frequency analysis, manage the ignore list, stream video with
styled subtitles, sync/manage Anki decks and card configs, chat with the
configured LLM provider, and generate speech (voice clone / voice design)
via the mlx-audio TTS sidecar.

## Base URL
`http://localhost:8000`

## Conventions
- REST routes follow `/api/<domain>/<resource>` with standard HTTP verbs.
- All responses are JSON; errors use `{"error": "<message>"}`.
- Route tags group endpoints in the OpenAPI docs at `/docs`.
- Controllers live in `app/controller/` and are registered via
  `register_all_blueprints()` in `app/module/app_module.py`.
- Request bodies are validated by form classes under `app/form/`.
- Objects implementing `to_dict()` serialize via `CustomJSONEncoder` /
  `CustomJSONResponse`.
- The server is run by uvicorn (`uvicorn app.main:app`); `app` is a
  `socketio.ASGIApp` wrapping the FastAPI app so `/socket.io/` is served by
  python-socketio and all other traffic falls through to FastAPI.
- In the Docker image the built client is served from `/` and `/assets`.

## Endpoints

### GET /health
Health check.

- **Response**: `{"status": "healthy"}`
- **Status**: `200 OK`

### GET /
Serves the built client's `index.html` (Docker image only; dev uses the Vite
server on `:5173`).

### GET /api/io/inputs
Lists the names of all input sources found under `input/`.
Video sources require a video and subtitles. An optional `.offset` file sets
the starting timestamp for audio extraction; the default is zero.

- **Response**: `{"inputs": string[]}`

### POST /api/frequency/process
Starts frequency analysis over the selected inputs on a background thread.
Progress is emitted on the `progress` socket event.
Subtitle analysis includes the final cue even without a trailing blank line.
Each word is represented internally by a `WordEntry` with its dictionary
definition and one sentence reference per occurrence. Results are ordered by
descending frequency and exported to JSON keyed by word, with
`frequency`, `definition` (an object or `false`), and `sentences` fields.

- **Body**: `{"inputs": string[], "word_check": bool, "freq_min": int, "requires_definition": bool, "min_word_length": int}`
- **Word Check**: When enabled, the body must also include `word_check_sid`, the connected Socket.IO session ID that receives prompts and answers them.
- **Response**: `{"status": "started"}`

### POST /api/word/ignore-list/export
Exports the ignore list to `.ignorelist.json`.

- **Response**: `{"ignore_list": string[]}`

### POST /api/word/ignore-list/sync
Syncs the ignore list with words pulled from an Anki deck field.

- **Body**: `{"deck_id": int, "field_name": string}`
- **Response**: `{"ignore_list": string[]}`

### GET /api/anki/decks
- **Response**: `{"decks": {<deck_name>: <deck_id>}}`

### GET /api/anki/models
- **Response**: `{"models": {<model_name>: <model_id>}}`

### GET /api/anki/models/{model_id}/fields
- **Response**: `{"fields": string[]}`

### GET /api/anki/decks/{deck_id}/cards
Returns the configured field value (default `Kanji`) for every card in a deck.

- **Response**: `{"cards": string[]}`

### POST /api/anki/decks/{deck_id}/cards
Creates a card in the deck via AnkiConnect.
This endpoint currently uses sample card values; its request does not carry
the selected word. Server callers can supply typed `AnkiValues` derived from
a `WordEntry` and an optional example sentence.

- **Body**: `{"deck_name": string, "model_name": string, "settings": {<field>: <key>}}`
- **Response**: `{"note": <note_id>}`

### GET /api/anki/configs/fields
Field names available on `AnkiValues` for card creation.

- **Response**: `{"fields": string[]}`

### GET /api/anki/configs
All saved Anki card configurations.

- **Response**: `{"configs": AnkiSettings[]}`

### GET /api/anki/configs/{config_id}
- **Response**: `{"config": AnkiSettings}` or `404 {"error": "Configuration not found"}`

### POST /api/anki/configs
Creates or updates an Anki card configuration.

- **Body**: `{"name": string, "deck_id": int, "deck_name": string, "model_id": int, "model_name": string, "settings": {...}, "id": string?}`
- **Response**: `{"message": "Anki configuration saved successfully."}`

### GET /api/video/stream/{source}
Streams the video for a named input source. Supports HTTP `Range` requests
(`206 Partial Content`) for seeking.

### POST /api/video/subtitles/{source}
Returns styled subtitles plus the frequency analysis for a video source.
Word check is always disabled for this endpoint.

- **Body**: same shape as `/api/frequency/process`
- **Response**: `{"content": {<word>: {"frequency": int, "definition": object|false, "content": JapaneseContent[]}}, "subtitles": string[]}`

### GET /api/system/capabilities
Returns `{"chat": bool, "tts": bool}` for the configured mode without probing
model servers. In the default `none` mode, both are false and the LLM and
speech routes (including generated audio) below are not registered.

### POST /api/llm/generate
Generates text from the configured LLM provider (MLX sidecar, Ollama, or OpenRouter).

- **Body**: `{"prompt": string, "system_prompt"?: string, "max_tokens"?: int}`
- **Response**: `{"response": string}`, `400` on validation failure, `500` on provider failure

### GET /api/llm/status
- **Response**: `{"provider": string, "available": bool, "config": {"temperature": float, "max_tokens": int, "timeout": int}}`

### POST /api/llm/describe
Suggests a one-time Qwen3-TTS VoiceDesign description for the text to
speak. The prompt uses three style references and asks for an original,
English description in one or two sentences (aiming for 25–45 words).
It asks for the native speaker's gender, age, pitch, timbre, pace, phrasing
or articulation, and emotion, with an accent only when appropriate. Japanese
is the default spoken language, with guidance on pitch accent, sentence
endings, and register; callers can select another language.
The service removes quoted input fragments, normalizes CJK punctuation,
joins labeled fields into prose, and keeps at most two sentences. If no usable
description remains, CJK characters persist, or the retained text exceeds 50
words or repeats a reference sentence, it quotes the rejected reply in one
correction attempt and returns an error if the retry fails.
This uses the same LLM gateway and provider configuration as chat, including
the MLX sidecar; new LLM providers are integrated there without changing this
endpoint.
No audio is generated.

- **Body**: `{"text": string, "language"?: string}` (both must be non-blank if supplied; `text` is required)
- **Response**: `{"description": string}`, `400` on invalid input, `500` on provider failure, empty output, or a rejected retry

### POST /api/speech/furigana

Accepts `{"text": string}` and returns `{"text": string}` with all whitespace
removed and known Japanese readings added in brackets as hiragana. For
example, `高く スマホに` becomes `高[たか]くスマホに`. Unknown readings are left
unchanged. A missing, non-string or blank `text` returns `400`. No TTS sidecar
request is made.

### POST /api/speech/generate
Generates speech via the `mlx_audio.server` sidecar (`TTS_SERVER_URL`,
default `http://localhost:8081/v1`, endpoint `POST /v1/audio/speech`).
Saves the MP3 under `server/output/` (locally a link to the root `output/`)
and returns a playable URL.

- **Body**:
  - `text` (string, required), `lang` (string, required)
  - `mode` (`"clone"` | `"generate"` — inferred from `name`+`ref` if omitted)
  - clone: `name` + `ref` (`VoiceProfile` name and `VoiceMood` mood);
    an unknown profile or mood is a `400`
  - generate: `instruct` (voice description)
  - optional `filename`, `instruct` (clone style hint), and sampling
    params `temperature`, `top_k`, `top_p`, `repetition_penalty`,
    `max_tokens`
- **Response**: `{"filepath": "/api/speech/output/<file>.mp3", "filename": string, "mode": string}`
- **Status**: `400` on validation failure, `500` on provider failure

When `TTS_REFERENCE_ROOT` is set, clone requests use reference paths
relative to the voices directory, rooted at that directory on the sidecar host.

### GET /api/speech/status
- **Response**: `{"provider": string, "available": bool, "config": {"clone_model": string, "design_model": string, "timeout": int}}`
  — health-checks the TTS sidecar.

The models default to the Qwen3-TTS Base (clone) and VoiceDesign (generate)
checkpoints named in the project spec; override them with `TTS_CLONE_MODEL` /
`TTS_DESIGN_MODEL` or YAML `tts.clone_model` / `tts.design_model`.

### Voice profiles (`/api/speech/profiles`)

A `VoiceProfile` has an `id`, a `name` and a list of `moods`. Each
`VoiceMood` has an `id`, a `mood` label, a `transcript` of its reference
audio, and an edit `recipe`. Every route that returns a profile returns
this shape; stored file paths are not exposed. Profile names are unique,
as are mood labels within a profile (1–100 characters each); transcripts
are 1–10,000 characters. A reference audio upload must be a `.wav` file of
at most 32 MiB holding uncompressed (PCM or float) mono or stereo audio up
to 3 minutes. Validation failures return `400`; unknown profiles, moods or
WAVs return `404`. These routes work without the MLX sidecar when TTS
routes are enabled.

| Method and relative path | Behavior |
| --- | --- |
| `GET /` | List voice profiles, sorted by name |
| `POST /` | Create a voice profile and first mood with multipart `name`, `mood`, `transcript`, `wav`, and optional JSON-string `recipe` |
| `POST /preview` | Render a draft reference WAV from multipart `wav` and JSON-string `recipe`, without saving |
| `GET /{profile_id}` | Read a voice profile and its moods |
| `PUT /{profile_id}` | Rename a profile with JSON `{"name": "..."}` |
| `POST /{profile_id}/moods` | Add a mood with multipart `mood`, `transcript`, `wav`, and optional JSON-string `recipe` |
| `PUT /{profile_id}/moods/{mood_id}` | Update the multipart `mood`, `transcript`, optional replacement `wav`, and optional JSON-string `recipe` |
| `GET /{profile_id}/moods/{mood_id}/audio` | Play the saved reference audio; use `?original=true` for the original WAV |
| `POST /{profile_id}/moods/{mood_id}/preview` | Return a rendered WAV for the multipart `recipe` and optional replacement `wav`, without saving |

Recipes specify `start` and optional `end` in seconds, a list of interior
`cuts` (up to 100, non-overlapping) with start/end times in the original
WAV, and `gain_db` (-60 to +24). Cuts apply only where they intersect the
kept trim range, but retain their original times. Every render starts from
the mood's `original.wav` (or the replacement upload), so edits never stack.
Renders keep the sample rate and channel count, are written as float WAV,
and reject gain that would clip; an empty recipe stores the source WAV
unchanged as `reference.wav`. The clone endpoint uses the mood's
`reference.wav` and transcript.
The local API stores `voices.json` and per-mood `original.wav` and
`reference.wav` under `TTS_VOICES_DIR` (YAML `tts.voices_dir`; default
`data/voices/`). When the manifest is absent, local startup copies valid
legacy `my_dataset/train.jsonl` entries and WAVs without modifying them;
otherwise a new installation starts with an empty manifest.
`python -m app.service.speech.import_legacy_voices` (`make voices/import`)
adds valid legacy moods missing from an existing manifest, matching
profiles by legacy id or name and moods by label, so reruns add nothing
and edited moods are kept. It skips invalid rows with a warning. Docker uses
the writable `./data/voices:/data/voices` bind mount.

### GET /api/speech/languages
- **Response**: `{"languages": string[]}` — languages supported by the
  TTS models.

### GET /api/speech/output/{filename}
Static mount serving generated MP3s from `server/output/`.

### GET /api/debug/serde
Debug endpoint returning a serialized sample object.

### GET /api/debug/fail
Debug endpoint that raises `ValueError` → `400`.

## Socket.IO events (`/socket.io/`)

| Event | Direction | Payload | Purpose |
|-------|-----------|---------|---------|
| `progress` | server → client | `{"progress": float}` | Percent complete during `/api/frequency/process` |
| `word_check` | server → client | `{"word": string, "frequency": int, "definition": object\|false}` | Ask the user whether they know a word |
| `word_response` | client → server | `{"word": string, "answer": bool}` | Answer from the prompted socket for its current word; `true` adds the word to the ignore list |
| `word_check_complete` | server → client | `{}` | Word check phase finished for all selected Mine inputs; video playback does not emit it |

## Error mapping
| Exception | Status | Body |
|-----------|--------|------|
| `KeyError`, `ValueError`, `TypeError` | 400 | `{"error": str(e)}` |
| `PermissionError` | 403 | `{"error": "Forbidden"}` |
| `FileNotFoundError`, `NotImplementedError` | 404 | `{"error": "Resource not found"}` |
| `RuntimeError` | 409 | `{"error": "Conflict: ..."}` |
| `OSError` | 415 | `{"error": "Unsupported media operation"}` |
| `AttributeError`, `RequestValidationError` | 422 | `{"error": "Unprocessable entity..."}` |
| `HTTPException` | raised code | `{"error": detail}` |
| `Exception` | 500 | `{"error": "Internal server error: ..."}` |
