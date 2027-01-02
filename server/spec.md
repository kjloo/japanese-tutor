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
- API responses are JSON unless serving media or static files. Exception
  handlers use an `error` field; some media errors return plain text.
- Route tags group endpoints in the OpenAPI docs at `/docs`.
- Controllers live in `app/controller/` and are registered via
  `register_all_blueprints()` in `app/module/app_module.py`.
- Controllers validate JSON through forms under `app/form/`, Pydantic models,
  or inline checks. Voice profile uploads use multipart forms.
- Endpoints using `CustomJSONResponse` serialize objects with `to_dict()`
  through `CustomJSONEncoder`.
- The server is run by uvicorn (`uvicorn app.main:app`); `app` is a
  `socketio.ASGIApp` wrapping the FastAPI app so `/socket.io/` is served by
  python-socketio and all other traffic falls through to FastAPI.

Configuration loads `app/resources/config-<ENV>.yaml` when present and
otherwise uses `config.yaml`; `ENV` defaults to `local`. Pytest forces
`ENV=testing`, and the ignored machine-local `config-local.yaml` is excluded
from Docker build contexts, so it cannot affect test runs, CI, or Compose
images. See the [README](../README.md#choosing-an-llm-mode) for LLM and TTS
overrides. Use `ANKI_SERVER_URL` for AnkiConnect and `MONGO_HOST`,
`MONGO_PORT`, `MONGO_USER`, and `MONGO_PASSWORD` for MongoDB connection
overrides.
MongoEngine stores known words in `word_list`, card configs in
`anki_settings`, and saved voice clone profiles in `voice_profiles`.

### Gateway and service pattern

Define a gateway ABC around the operations the service needs, rather than a
vendor's transport API. Exchange provider-neutral dataclasses for structured
data and use domain errors at the boundary. The adapter owns wire payloads,
query syntax, encoding, and transport exceptions; the service owns
application policy. Give each class its own matching snake_case file.
Wire the default adapter in `app/module/` and accept the gateway in service
constructors so tests can substitute an in-memory fake from
`tests/fakes/` without patching the transport.

In [the Anki gateway](app/gateway/anki/), `AnkiGateway` is the contract,
`AnkiConnectGateway` implements it,
and `gateway_module` selects the adapter. `AnkiService` looks up collection
data and `AnkiExporter` owns field mapping, audio and safe duplicate cleanup.
The gateway exchanges provider-neutral `AnkiNoteDraft`, `AnkiNote`,
`AnkiModel`, and `AnkiNotePreflight` records; only the adapter translates
AnkiConnect payloads. Transport failures include the credential-redacted
endpoint and underlying reason in the raised `ServiceError`.
The gateway signals whether a duplicate rejection was confirmed, deriving that
outcome only from AnkiConnect application errors rather than transport
failures; the exporter only attempts cleanup of media known to belong to that
export.

- [S3 media](app/gateway/s3/): `VoiceProfileRepository` uses `S3Gateway`
  for WAVs and avatars, with `LocalS3Gateway` storing objects under the
  configured voices directory.
- [TTS](app/gateway/speech/tts_gateway.py): `TTSService` builds
  `TTSSynthesisRequest` records; `ConfiguredTTSGateway` translates them
  for the configured speech synthesis provider.
- [LLM](app/gateway/llm/llm_gateway.py): `LLMService` uses `LLMGateway`
  for prompting and status. `ConfiguredLLMGateway` translates typed
  `LLMMessage` chat records and applies provider-specific options. The
  status contract returns an `LLMProviderInfo` record.
- [STT](app/gateway/speech/stt_gateway.py): `STTService` uses
  `ConfiguredSTTGateway` by default; the contract returns a
  `Transcription` and raises domain `TranscriptionError` failures.
- [Dictionary](app/gateway/dictionary/dictionary_gateway.py): speech,
  Anki preparation, mining, and tutor vocabulary use `DefinitionService`
  for normalized lookups. `JmdictGateway` owns the bundled archive and
  romanization. Speech reads senses without computing readings; Word
  Check reuses the short definition already attached to the mining entry.
- [Morphology](app/gateway/morphology/morphology_gateway.py):
  `FugashiMorphologyGateway` shares the UniDic tagger across the services
  that analyze Japanese text and converts its output to `MorphToken` records.
  Sentence word analysis owns written inflections and verb selection for
  Anki preparation. Mining, furigana, and tutoring retain their own policies.
- [Mining storage](app/gateway/storage/mining_storage_gateway.py) supplies
  source IDs and seekable media streams, and saves mining output. Video
  responses read bounded chunks for both full and range requests.
  [FFmpeg](app/gateway/media/ffmpeg_media_gateway.py) reuses local files
  or stages provider streams to temporary disk files for processing. The
  local storage adapter preserves existing export names and audio labels.

### Repository and data-access pattern

Anki settings and ignore-list services use domain-specific repository ABCs
under `app/repository/`. Mongo adapters own the document mapping, queries,
and indexes; callers receive typed records or plain values. Defaults live
in `app/module/repository_module.py`, and tests can substitute reusable fakes
from `tests/fakes/`. Keep Mongo-specific behavior in integration tests.
The ignore-list contract distinguishes an uninitialized store (`None`)
from a deliberately empty list (`[]`).

`VoiceProfileRepository` is a service coordinating metadata, validation,
and audio and avatar storage. Its metadata gateway follows the same
contract and adapter pattern and is wired in `gateway_module.py` alongside
the separate S3 media gateway. Clone references and name prechecks query
one exact name; MongoDB's unique index remains authoritative for nonempty
names. `SessionVoiceRepository` instead stores temporary WAV and transcript
pairs locally for 24 hours. The speech sidecar needs a local WAV path, and
session voices have no durable profile document.

## Endpoints

### GET /health
Health check.

- **Response**: `{"status": "healthy"}`
- **Status**: `200 OK`

### GET /
In Docker, FastAPI serves the built client's `index.html` at `/`, `/mine`,
`/settings`, `/settings/profile`, `/settings/voice-profiles`, and
`/settings/anki`, and at `/chat` and `/tts` only when model features are enabled.
Bundles are mounted at `/assets`, and the branding SVG is served at
`/japanese-tutor.svg`. There is no catch-all HTML route.
Local development uses the Vite server on `:5173`.

### GET /api/io/inputs
Lists source directory names discovered at startup under the canonical
`server/input/` (`/server/server/input` in Docker). A `.txt` file takes
precedence over a media file (`.mp4`, `.mkv`, or `.mp3`) paired with `.srt`
or `.vtt` subtitles. A standalone subtitle file is not a source. SRT is
converted to WebVTT with FFmpeg. An optional `.offset` file sets the
starting timestamp for media audio extraction (default zero).

- **Response**: `{"inputs": string[]}`

### POST /api/frequency/process
Starts frequency analysis over the selected inputs on a background thread.
Progress is emitted on the `progress` socket event.
Subtitle analysis includes the final cue even without a trailing blank line.
Each word is represented internally by a `WordEntry` with its dictionary
definition and one sentence reference per occurrence. Results are ordered by
descending frequency and exported to JSON keyed by word, with
`frequency`, `definition` (an object or `false`), and `sentences` fields.
Each source writes `server/output/mine/<source>/<source>_sub.json`
(`/server/server/output/mine/<source>/` in Docker); mined media cues can produce
MP3s alongside it. If no selected names match discovered sources, the
request still returns `started`, but no files or events are produced.

- **Body**: `{"inputs": string[], "word_check": bool, "freq_min": int, "requires_definition": bool, "min_word_length": int}`
- **Defaults**: `word_check=true`, `freq_min=2`, `requires_definition=false`,
  `min_word_length=1`. A nonempty `inputs` list is required.
- **Word Check**: When enabled, the body must also include `word_check_sid`, the connected Socket.IO session ID that receives prompts and answers them.
  If that socket is disconnected when analysis finishes (even if no words
  qualify), while waiting for an answer, or before the next prompt can be
  registered, the run stops without treating the disconnect as
  an answer, exporting the abandoned source, or broadcasting completion or
  progress for it. Earlier exports and explicit answers are preserved, and
  other sessions' prompts are unaffected.
- **Response**: `{"status": "started"}`

### POST /api/word/ignore-list/export
Exports the in-memory ignore list to `server/.ignorelist.json`.

- **Response**: `{"ignore_list": string[]}`

### POST /api/word/ignore-list/sync
Merges words pulled from an Anki deck field and the in-memory list into MongoDB
in one repository write.
Existing words are retained. On startup, if MongoDB has no `word_list` document
yet, the server loads `server/.ignorelist.json` (falling back to a legacy root
`.ignorelist.json` only when `server/.ignorelist.json` is missing) and persists
those words into MongoDB; an existing `word_list` document (even `[]`) is never
overwritten from disk.

- **Body**: `{"deck_id": int, "field_name": string}`
- **Response**: `{"ignore_list": string[]}`

### GET /api/anki/decks
- **Response**: `{"decks": {<deck_name>: <deck_id>}}`

### GET /api/anki/models
- **Response**: `{"models": {<model_name>: <model_id>}}`

### GET /api/anki/models/{model_id}/fields
- **Response**: `{"fields": string[]}`

### GET /api/anki/decks/{deck_id}/cards
Returns values from the fixed `Kanji` field, skipping notes without it.

- **Response**: `{"cards": string[]}`

### POST /api/anki/prepare
Requires a nonblank sentence or word and prepares editable values without creating
a note. UniDic finds candidate content words in sentence order; the
bundled dictionary supplies definition, kana, romaji without internal spaces,
and comma-separated English part-of-speech labels from JMdict, when available. The
first candidate is selected by default. An explicitly selected inflected
verb resolves to its dictionary form, using the sentence or analyzing the
supplied word on its own. The selected base word supplies the word fields,
including the dictionary lookup when it is not a sentence candidate. The server
generates furigana locally. Only `include_translation: true` sends the
sentence to the configured LLM for an English translation. A word-only draft
uses the dictionary and token features without generating sentence fields.
The flag defaults
to false. When translation is not requested or the provider is unavailable,
translation is null and dictionary values and furigana are still returned.
Conjugation is the selected word's first written occurrence in the sentence,
including inflection endings or the unchanged spelling. A standalone
non-conjugating word, such as a noun, uses its unchanged spelling. Pitch accent comes
from UniDic token features when available.
The `include_word_audio` flag also defaults to false. When it is true and
`word_audio_voice` supplies TTS voice parameters, the selected word is
synthesized in its base form as its own clip, with the base word in its
filename. The filename is null if audio is not requested
or a word, voice or TTS provider is unavailable; the other prepared values
still return.

- **Body**: `{"sentence"?: string, "word"?: string, "include_translation"?: boolean, "include_word_audio"?: boolean, "word_audio_voice"?: {<TTS voice parameters>}}`
- **Response**: `{"sentence_furigana": string, "translation": string | null, "words": [{"word": string, "values": {<key>: string}}], "selected_word": string | null, "word_audio_filename": string | null, "values": {<key>: string}}`
- **Errors**: `400` for invalid fields in the body object (including a
  missing or blank sentence when no word is provided), `422` if the request body is missing or is
  not a JSON object.

### POST /api/anki/decks/{deck_id}/cards
Creates an Anki note in the selected deck and note type. The exporter
resolves the URL `deck_id` and body `model_id`, verifies that they match
`deck_name` and `model_name`, and checks all mapped destination fields
before writing anything. A stale mapping error names the missing fields.
Each key in `settings` is an Anki field name and its value is one
`AnkiValues` key.
Unknown and blank values are ignored. A draft without mapped text or audio
is rejected with `400`; the exporter never substitutes sample content.
Server callers can also supply typed values from a word entry and example.
For both create and update, line breaks in mapped `definition` values are
sent as HTML `<br>` so they display on separate lines in Anki.

If a sentence is provided and `sentence_furigana` is mapped but missing,
the server generates bracketed hiragana readings. Optional `audio_filename`
and `word_audio_filename` identify distinct generated MP3 basenames in the TTS
output directory by default. The export service accepts an interchangeable
media resolver that supplies filenames and bytes without exposing storage
details. The server checks whether Anki can add the note only
when there is audio to upload, and does so before uploading. It stores the
audio under a distinct unused media name with replacement disabled, then
creates the note. Each resulting `[sound:…]` reference fills only its own
mapped source: `sentence_audio` or `audio`, respectively. Unmapped destinations or
explicitly supplied audio values are not replaced. AnkiConnect errors fail the
request even when returned in HTTP 200. After creation the server best-effort
opens the note with `guiEditNote`. Duplicate notes return `409` with
guidance to update in the exporter; a duplicate found during preflight
never uploads media. If Anki
explicitly rejects the subsequent add as a duplicate, the server removes
only the newly uploaded file when Anki returned its exact unused name.
Uncertain add outcomes and unexpected media names never trigger deletion.
Other preflight rejections return `400`; a missing mapped recording to
upload returns `404`; AnkiConnect failures return `502`.

- **Body**: `{"deck_name": string, "model_id": integer, "model_name": string, "settings": {<field>: <key>}, "values"?: {<key>: string}, "audio_filename"?: string, "word_audio_filename"?: string}`
- **Response**: `{"note": <note_id>}`

### GET /api/anki/decks/{deck_id}/notes
Searches Anki for notes in the selected deck for explicit updates, with
an optional `query` to match note text and optional `model_id` to restrict
the note type. A plain Japanese query also finds text split by Anki-style
bracketed furigana (for example, `覆う` matches `覆[おお]う`). When an
optional `reading` is supplied, a word query is required and matches must
have that exact reading, either in bracketed furigana on the whole word
(for example, `食べる[たべる]`) or its kanji, or as a separate kana field
alongside the base word. The server pages through
Anki results, filters by reading when supplied, exact deck and the
requested note type, then returns up to 50 matches. Each result
includes `note_id`, `model_name` and a `fields` map of
names to full saved values.

### PUT /api/anki/decks/{deck_id}/cards/{note_id}
Updates the specified Anki note using the same body as create. The server
validates the destination and mappings as for Create, then checks the
selected note's deck, type and fields before uploading audio. Only
explicitly supplied, mapped, nonblank text that differs from the current
value and explicitly requested mapped audio are applied. Unchanged values
alone produce an empty update result without writing the note.
Updates do not use sample data, clear omitted fields, or change review
history. Existing media is never deleted by an update.

- **Response**: `{"note": <note_id>, "fields": {<field>: <saved_value>}}`
  Only updated fields are returned. For uploaded audio, the saved value
  references the exact Anki media filename.
- **Errors**: `404` if the note or a mapped recording to upload is
  not found, `400` for invalid or empty updates, `502` for AnkiConnect failures.

### GET /api/anki/configs/fields
Field names available on `AnkiValues` for card creation.
The optional `source` query parameter accepts `tts`, `mining`, or `chat`.
Chat supports sentence audio and Tutor explanation, but not synthesized word
audio. Mining and TTS exclude Tutor explanation. Omitting the filter returns
all fields.
An invalid source returns `400`.

- **Response**: `{"fields": string[]}`

### GET /api/anki/configs
Lists saved Anki card configurations. The optional `source` query parameter
filters by `tts`, `mining`, or `chat`; an invalid source returns `400`.
Configurations saved before sources were introduced are treated as mining.
Names are unique; responses serialize MongoDB IDs as string `_id` fields
(the save request uses `id`).

- **Response**: `{"configs": AnkiSettings[]}`

### GET /api/anki/configs/{config_id}
- **Response**: `{"config": AnkiSettings}` or `404 {"error": "Configuration not found"}`

### POST /api/anki/configs
Creates or updates an Anki card configuration.

- **Body**: `{"name": string, "deck_id": int, "deck_name": string, "model_id": int, "model_name": string, "settings": {...}, "id"?: string, "source"?: "tts" | "mining" | "chat"}`. The default source is `mining`.
- **Mapping**: `settings` must be a nonempty mapping from nonblank Anki field
  names to nonblank source field names listed by `GET /api/anki/configs/fields`
  for the selected source.
- **Default**: Optional boolean `is_default` (defaults to `false`). Setting it
  to `true` selects this preset as the default for its source only. The preset
  and its field mapping are saved to MongoDB before the source's default
  pointer is switched atomically, so a failed switch leaves the prior default
  in place. Saving the current default with `false` clears that source's
  default. Legacy default flags seed the source's pointer on first use;
  missing or mismatched targets are not treated as defaults. Configurations
  store a field mapping, not a target note.
- **Response**: `{"message": "Anki configuration saved successfully.", "config": AnkiSettings}`
- **Errors**: `400` for an invalid mapping; `409` when the configuration name
  or source default conflicts with an existing configuration.

### GET /api/video/stream/{source}
Streams the video for a named input source. Seeking uses byte ranges with an
explicit start and optional end (`206 Partial Content`). Malformed range
headers return `400`; ranges past the end of the file return `416`.

### POST /api/video/subtitles/{source}
Returns styled subtitles from the URL source and frequency analysis from
`inputs[0]` in the body; the client sends the same source in both places.
Word Check is not run.

- **Body**: nonempty JSON object with the settings from `/api/frequency/process`;
  no Socket.IO session ID is required.
- **Response**: `{"content": {<word>: {"frequency": int, "definition": object|false, "content": JapaneseContent[]}}, "subtitles": string[]}`
  Each `JapaneseContent` has a `sentence` and nullable `start_time`,
  `end_time`, and `audio`.

### GET /api/system/capabilities
Returns `{"chat": bool, "tts": bool, "stt": bool}` for the configured mode without probing
model servers. In the default `none` mode, all are false and the LLM and
speech routes (including generated audio and transcription) below are not
registered.

### POST /api/llm/generate
Generates text from the configured LLM provider (MLX sidecar, Ollama, or OpenRouter).
MLX requests include `chat_template_kwargs: {"enable_thinking": false}` so
thinking-capable MLX models return final content directly instead of spending
the response budget on hidden reasoning.

- **Body**: `{"prompt": string, "system_prompt"?: string, "max_tokens"?: int}`
- **Defaults**: a Japanese-focused system prompt and 2048 max tokens when omitted.
- **Response**: `{"response": string}`, `400` on validation failure, `500` on provider failure

### POST /api/llm/chat
Continues a Japanese conversation with the Conversation Partner through the
configured LLM provider.
The caller sends the thread on every turn; the server does not save sessions.

- **Body**: `messages` is a nonempty list of `{role, content}` objects.
  Roles are `user` and `assistant`, content must be a nonblank string, and
  the last message must be from `user`.
- **Conversation settings**: `jlpt_level` (`N5`–`N1`, default `N5`) guides grammar,
  vocabulary, and kanji. `register` is `casual` (default) or `professional`.
  `mode` is `everyday` (default), `vocabulary`, or `grammar`. The latter
  two accept an optional `target_item` string, or let the model select one
  and reuse it in context. A compact prompt asks for one or two natural
  Japanese sentences from the friendly Conversation Partner in the selected
  register, without pausing for vocabulary explanations. The partner follows
  the learner's topic, answers questions directly from its own perspective
  before adding anything, and varies questions with reactions and suggestions.
  When the learner only gives a brief acknowledgment, the partner takes
  the initiative to advance the current topic. After ending a reply with a
  question, the partner is encouraged to react or suggest something rather
  than end with another question.
  It asks for common expressions that fit the topic, register, and level
  rather than prompting for particular sound words, slang, or references.
  Expressive wording is welcome when it fits naturally, not as an extra
  requirement. The partner preserves the established time, place, and roles
  unless the learner asks to change the situation. It does not invent prior
  dialogue or take over the learner's plans or actions. It opens in character
  in the learner's scene if provided, or in one concrete shared scene
  otherwise, without describing the exercise or
  giving target-specific examples. If meaning is unclear, the partner asks
  a short clarifying question.
  Explicit targets are encouraged in the opening and when the preceding
  partner reply did not use them unquoted. Missing a due target is a soft
  issue; the retry prompt prioritizes answering the learner, preserving
  continuity, and clarifying unclear input over inserting the target.
  Blank or null targets are treated as omitted.
- **Partner identity**: Optional `partner_name` supplies the name the tutor
  should use when introducing itself. It is trimmed, limited to 100
  characters, and treated as omitted when blank or null. Latin tokens in
  that name are allowed, including for English-only saved clone profiles.
- **Known words**: Optional `known_words` is a list of strings. When omitted,
  the partner uses the app's known-word list; an explicit empty list overrides
  that default. The full list is used for N+1 scoring but not sent in the
  conversation prompt. The prompt assumes common vocabulary and grammar at
  or below the selected level are familiar even when the list is sparse.
  The scorer uses unique UniDic content-word lemmas. It excludes the full
  saved list, words the learner used, the selected target, and vocabulary
  whose bundled JMdict export priority is within the selected level's
  commonality band. Minimum priority scores are N5: 610, N4: 600, N3: 500,
  N2: 200, and N1: 100. These progressively broader bands approximate
  commonality; neither JMdict priority nor UniDic gives official JLPT
  labels, and the scorer does not assess grammar or individual senses.
  Up to two other less-common lemmas are allowed. Additional ones prompt
  soft coaching, not a hard rejection, including when the saved list is empty.
- **Generation**: Optional `max_tokens` is a positive integer (default 1000).
  MLX tutor chat uses the configured LLM temperature capped at 0.3.
  Other providers and non-tutor generation keep the configured temperature.
  Blank or non-Japanese replies, unexpected Latin text, script/think markup,
  and learner echoes (including mirrored questions with substantial content
  overlap) are unusable. Repeating the previous reply or one of its
  sentences verbatim, ending consecutive replies with questions, and
  opening with a question in response to a question are soft issues.
  These checks can recognize likely questions without punctuation, using
  common endings and, for the learner, interrogative words. They do not
  infer speech intonation. A necessary clarification can still be returned.
  Excessive length, clear register mismatches, quoting the target as a term,
  and missing a due target are issues the partner tries to
  correct, not reasons to erase an otherwise usable reply. The server
  prefers a reply with no issues and makes at most three attempts. If no
  clean reply is produced, it prefers usable replies with fewer of these
  repetition or question issues, then replies without quoted targets,
  then those that include the target when due. It ranks
  those by the remaining pedagogical issues and vocabulary
  excess, favoring the earlier reply in a tie. These checks
  are heuristic; they do not certify naturalness.
- **Response**: `{"response": string}`, `400` on validation failure, `500` if
  no usable reply is available.

### POST /api/llm/explain
Generates a separate English-language Tutor lesson about a selected
Conversation Partner reply. Earlier turns provide context; the endpoint does
not continue the conversation or generate audio.

- **Body**: `messages` is a nonempty list of `{role, content}` objects with the
  same roles and nonblank content as Chat, ending with the selected
  `assistant` reply. Optional `jlpt_level`, `register`, `mode`, and `target_item`
  use the Chat defaults and values. Optional `max_tokens` must be a positive
  integer (default 1200).
- **Response**: `context` is a string; `sentences` contains
  `{sentence, reading, translation, explanation}`, `grammar` contains
  `{point, meaning, usage}`, and `expressions` contains
  `{expression, reading, meaning, nuance}`. The lesson contains one entry
  per sentence of the selected reply, in order; grammar and
  expressions must reference text in that reply, not earlier turns. The
  lesson prompt asks for English explanations and Japanese examples. Kana
  readings come from the installed Japanese dictionary for sentences and
  expressions containing kanji; unknown readings are omitted. The lesson asks
  for explanations of interjections, onomatopoeia,
  and media or cultural references in context when present. The server
  checks lesson structure, sentence coverage, grounded notes, and whether
  the explanatory prose looks English, allowing quoted Japanese examples.
- **Errors**: `400` on invalid input; `500` if the model fails to provide a
  valid lesson after three attempts. Unstructured output is not returned as a lesson.

### GET /api/llm/status
Checks the configured provider's `/models` endpoint, unlike the capabilities
route, which only reads configuration.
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
joins labeled fields into prose, and keeps at most two sentences. A blank
provider reply fails immediately. If no usable description remains, CJK
characters persist anywhere in the normalized reply, or the retained text
exceeds 50 words or repeats a reference sentence, it quotes the rejected reply in one
correction attempt and returns an error if the retry fails.
This uses the same LLM gateway and provider configuration as chat, including
the MLX sidecar; new LLM providers are integrated there without changing this
endpoint.
No audio is generated.

- **Body**: `{"text": string, "language"?: string}` (both must be non-blank if supplied; `text` is required)
- **Response**: `{"description": string}`, `400` on invalid input, `500` on provider failure, empty output, or a rejected retry

### POST /api/llm/translate

Accepts `{"text": string}` and returns `{"translation": string}` in natural
English using the same configured LLM gateway as Anki preparation. Missing,
non-string, or blank text returns `400`; a provider failure or empty translation
returns `500`. This route is not registered when `LLM_PROVIDER=none`.

### POST /api/speech/transcribe
Transcribes recorded Japanese speech. Available only when `STT_PROVIDER` is
`faster-whisper` and `LLM_PROVIDER` is not `none`; otherwise it returns 404
and the `stt` capability is false. It does not call the LLM provider.

Request: `multipart/form-data` with one file field, `audio`. The part's
content type must be `audio/webm`, `audio/ogg`, `audio/mp4`, `audio/mpeg`,
`audio/wav`, or `audio/x-wav` (codec parameters are ignored). Limits are
10 MiB and 120 seconds. The server decodes the container and resamples to
16 kHz mono; the language is fixed to Japanese. Nothing is stored.

Response: `{"text": str, "language": "ja", "duration": seconds,
"latency_ms": int, "provider": str, "model": str}`.

Errors are `{"error": message, "code": code}`:

| Status | `code` | Cause |
| --- | --- | --- |
| 400 | `invalid_audio` | Empty or undecodable audio |
| 413 | `audio_too_large`, `audio_too_long` | Over a limit |
| 415 | `unsupported_media_type` | Content type not listed above |
| 422 | `no_speech` | Silence or no recognizable speech |
| 503 | `provider_unavailable` | The model could not be loaded |
| 500 | `transcription_failed` | Inference failed |

A request without the `audio` field gets FastAPI's standard 422 response.

### POST /api/speech/furigana

Accepts `{"text": string}` and returns `{"text": string}`. Input whitespace is
removed, and known Japanese readings are added in brackets as hiragana. Each
furigana block is preceded by one ASCII space unless it starts the result.
For example, `テンション高く スマホに` becomes `テンション 高[たか]くスマホに`.
Text with unknown readings is not annotated. A missing, non-string or blank
`text` returns `400`. No TTS sidecar request is made.

### GET /api/speech/definition

This route is not registered when `LLM_PROVIDER=none`.

Requires the `word` query parameter; omitting it returns `422`. The
server NFKC-normalizes and trims the word before looking it up in the
bundled English JMdict. Returns `200` with the existing formatted
`definition` and a `definitions` array of distinct English sense strings in
dictionary order. A blank or unknown word returns
`{"definition": null, "definitions": []}`. Does not call Anki or the LLM.

### POST /api/speech/words

Accepts `{"text": string}` and returns `{"words": [string, ...]}`. Uses the
same local Japanese analysis as Anki preparation: NFKC-normalized content
words are returned in base form when available, deduplicated in sentence
order. Empty or blank text returns `{"words": []}`; a missing or non-string
value returns `400`. It does not call a model provider and is not registered
when `LLM_PROVIDER=none`.

### POST /api/speech/generate
Generates speech via the `mlx_audio.server` sidecar (`TTS_SERVER_URL`,
default `http://localhost:8081/v1`, endpoint `POST /v1/audio/speech`).
Saves the MP3 under the canonical `server/output/tts/` (`/server/server/output/tts`
in Docker) and returns a playable URL.

- **Body**:
  - `text` (string, required), `lang` (string, required)
  - `mode` (`"clone"` | `"generate"` — clone is inferred from
    `session_voice_id` or `name`+`ref` if omitted)
  - clone: either `name` + `ref` (`VoiceProfile` name and `VoiceMood` mood)
    or `session_voice_id`; an unknown saved profile or mood or an incomplete
    saved profile is a `400`,
    and an unknown or expired session voice is a `404`
  - generate: required `instruct` (voice description); ignored in clone mode
  - optional `filename` (legacy alias `out`) and sampling
    params `temperature`, `top_k`, `top_p`, `repetition_penalty`,
    `max_tokens`
- **Response**: `{"filepath": "/api/speech/output/<file>.mp3", "filename": string, "mode": string}`
- **Status**: `400` on validation failure, `500` on provider failure

Output filenames use a numeric suffix starting at `_01`. If no filename is
given, the stem uses the profile name (or `Design`) and language.

When `TTS_REFERENCE_ROOT` is set, clone requests use reference paths
relative to the voices directory, rooted at that directory on the sidecar host.

### POST /api/speech/session-voice

Creates a short VoiceDesign WAV once and returns
`{"session_voice_id": string, "transcript": string}` with status `201`.
Send `instruct` (1–1000 characters), optionally `lang` (defaults to Japanese)
and `seed_text` (up to 300 characters, defaults to a short Japanese line).
Provide a sample in the requested language when using a language other than
Japanese. Invalid input returns `400`; unavailable or invalid sidecar audio
returns `502`. The WAV and transcript are published together under
`TTS_VOICES_DIR/_sessions`, never listed as saved voice profiles. References
expire after 24 hours; expired files are removed when another is created.

### GET /api/speech/status
- **Response**: `{"provider": string, "available": bool, "config": {"clone_model": string, "design_model": string, "timeout": int}}`
  — health-checks the TTS sidecar using its `/models` endpoint.

The models default to the Qwen3-TTS Base (clone) and VoiceDesign (generate)
checkpoints named in the project spec; override them with `TTS_CLONE_MODEL` /
`TTS_DESIGN_MODEL` or YAML `tts.clone_model` / `tts.design_model`.

### Voice profiles (`/api/speech/profiles`)

A `VoiceProfile` has an `id`, a `name`, a `japanese_name`, a `has_avatar` flag
and a list of `moods`. Each
`VoiceMood` has an `id`, a `mood` label, a `transcript` of its reference
audio, and an edit `recipe`. Every route that returns a profile returns
this shape; stored file paths are not exposed. Profile names are unique,
as are mood labels within a profile (1–100 characters each); transcripts
are 1–10,000 characters. A reference audio upload must be a `.wav` file of
at most 32 MiB holding uncompressed (PCM or float) mono or stereo audio up
to 3 minutes. Domain validation failures return `400`; missing required
form fields or invalid request shapes can return `422`. Unknown profiles,
moods or WAVs return `404`. These routes work without the MLX sidecar when TTS
routes are enabled.

| Method and relative path | Behavior |
| --- | --- |
| `GET` (base path, no trailing slash) | List voice profiles, sorted by name |
| `POST` (base path, no trailing slash) | Create a voice profile and first mood with multipart `name`, `japanese_name`, `mood`, `transcript`, `wav`, and optional JSON-string `recipe`; returns `201` |
| `POST /preview` | Render a draft reference WAV from multipart `wav` and JSON-string `recipe`, without saving |
| `GET /{profile_id}` | Read a voice profile and its moods |
| `PUT /{profile_id}` | Rename or repair a profile with JSON `{"name": "Kyoko", "japanese_name": "きょうこ"}` |
| `PUT /{profile_id}/avatar` | Upload or replace the picture with multipart `file`; returns the updated profile |
| `GET /{profile_id}/avatar` | Return the saved PNG with `Cache-Control: no-cache`, or `404` if unset |
| `DELETE /{profile_id}/avatar` | Remove the saved picture; returns `204` |
| `POST /{profile_id}/moods` | Add a mood with multipart `mood`, `transcript`, `wav`, and optional JSON-string `recipe`; returns `201` |
| `PUT /{profile_id}/moods/{mood_id}` | Update multipart `mood` and `transcript`, with optional replacement `wav` and JSON-string `recipe`. If omitted, the recipe is kept for the current WAV or reset for a replacement. |
| `GET /{profile_id}/moods/{mood_id}/audio` | Play the saved reference audio; use `?original=true` for the original WAV |
| `POST /{profile_id}/moods/{mood_id}/preview` | Return a rendered WAV for the multipart `recipe` and optional replacement `wav`, without saving |

The English `name` remains the clone lookup key. Create and rename require
both names, each 1–100 characters. The English name uses ASCII Latin letters
only; the Japanese name uses hiragana, katakana or kanji with Japanese
prolongation and iteration marks. Spaces, punctuation, numbers, symbols,
and characters from the wrong script return `400`.
Existing manifests may omit either name; omitted names are returned as
empty strings. Incomplete or invalid profiles remain readable and editable
with their existing recordings, but cannot be used for clone generation
until both names are repaired.
Profiles without a saved picture have `has_avatar: false`.

Recipes specify `start` and optional `end` in seconds, a list of interior
`cuts` (up to 100, non-overlapping) with start/end times in the original
WAV, and `gain_db` (-60 to +24). Cuts apply only where they intersect the
kept trim range, but retain their original times. Every render starts from
the mood's `original.wav` (or the replacement upload), so edits never stack.
Renders keep the sample rate and channel count, are written as float WAV,
and reject gain that would clip; an empty recipe stores the source WAV
unchanged as `reference.wav`. The clone endpoint uses the mood's
`reference.wav` and transcript.
`VoiceProfileGateway` stores profile IDs, names, moods, recipes and media
object keys in MongoDB. The named English clone lookup key is unique;
legacy profiles with missing names can still be repaired. Profile WAVs and
both clone and learner avatars remain in the S3-style object gateway
backed by local files under `TTS_VOICES_DIR` (YAML `tts.voices_dir`;
default `data/voices/`). The learner avatar retains its own fixed key and
does not have a clone profile document. The local adapter provides file
paths for the MLX speech sidecar. Docker bind-mounts `./data/voices` at
`/data/voices`.

The API does not read or create `voices.json`. To import it, start MongoDB
(`make infra/up` for the default local deployment), stop writes to voice
profiles, and back up both the legacy directory and the destination stores.
Run `make voices/migrate DRY_RUN=1` to check the import, then
`make voices/migrate` to apply it. Use `SOURCE_DIR=/path/to/legacy/voices`
to override only the source directory; the destination uses the app's
MongoDB and voice-storage configuration. The importer preserves IDs and
media keys, uploads missing destination objects when present at the source,
and leaves the manifest untouched. It skips existing profile IDs without
checking or writing their media, so reruns neither overwrite newer edits
nor repair missing media for existing profiles. Invalid records, missing
media for new profiles, and conflicting names cause a nonzero exit code.
Neither the API nor this importer reads `my_dataset/`; see the README for
the separate legacy dataset importer.

### Learner picture (`/api/speech/learner/avatar`)

The same endpoints serve My Profile in Settings and the Chat session setup.
They remain available when model features are disabled.

Use `GET /status` to read `{"has_avatar": boolean}`, `PUT` with multipart
`file` to save or replace the learner picture, `GET` to read it as PNG
(`Cache-Control: no-cache`; `404` if unset), and `DELETE` to remove it
(`204`). Learner and clone uploads accept PNG, JPEG, WebP and GIF no
larger than 5 MiB, with each input dimension at most 8192 pixels and at
most 32 million input pixels in total. Invalid inputs return `400`.
Both paths save a single frame as a PNG under `TTS_VOICES_DIR`. Images
larger than 512 × 512 pixels are proportionally resized to fit, and
smaller images keep their dimensions.

### GET /api/speech/languages
- **Response**: `{"languages": string[]}` — the app's fixed TTS language
  list, not a provider discovery call.

### GET /api/speech/output/{filename}
Static mount serving generated MP3s from the canonical `server/output/tts/`.

### GET /api/debug/serde
Debug endpoint returning a serialized sample object.

### GET /api/debug/fail
Debug endpoint that raises `ValueError` → `400`.

## Socket.IO events (`/socket.io/`)

| Event | Direction | Payload | Purpose |
|-------|-----------|---------|---------|
| `progress` | server → client | `{"progress": float}` | Broadcast percent complete after each processed source is exported |
| `word_check` | server → client | `{"word": string, "frequency": int, "definition": object\|false}` | Ask the requesting session whether it knows a word |
| `word_response` | client → server | `{"word": string, "answer": bool}` | Answer from the prompted socket for its current word; `true` adds the word to the ignore list |
| `word_check_complete` | server → client | `{}` | Broadcast after analyzing the final matched input and any prompts, before its media/JSON export, even if Word Check was off; not emitted by video playback |

Word Check lists each distinct dictionary spelling, gloss group and reading
once, in dictionary order; only fields with multiple values are numbered.

## Error mapping
| Exception | Status | Body |
|-----------|--------|------|
| `KeyError`, `ValueError`, `TypeError` | 400 | `{"error": str(e)}` |
| `PermissionError` | 403 | `{"error": "Forbidden"}` |
| `FileNotFoundError`, `NotImplementedError` | 404 | `{"error": "Resource not found"}` |
| `RuntimeError` | 409 | `{"error": "Conflict: ..."}` |
| `OSError` | 415 | `{"error": "Unsupported media operation"}` |
| `AttributeError` | 422 | `{"error": "Unprocessable entity: ..."}` |
| `RequestValidationError` | 422 | `{"error": "Unprocessable entity", "detail": [...]}` |
| `HTTPException` | raised code | `{"error": detail}` |
| `Exception` | 500 | `{"error": "Internal server error: ..."}` |
