# Japanese Tutor

Mine vocabulary from Japanese text and subtitled media, track words you know,
and turn words into Anki cards. Chat and text-to-speech (TTS) are optional;
you do not need a model, API key, or Apple Silicon for the core app.

The MVP focuses exclusively on learning Japanese. We may expand to other
languages in the future.

## Quickstart with Chat & TTS

On an **Apple Silicon Mac (macOS 14+, native arm64 shell)**, install Git LFS,
Make, Python 3.13, and Docker with Compose 2.24+. Install FFmpeg and C/C++
build tools for a host API and Node.js 24 with npm for Vite. See
[local prerequisites](#quickstart) for installation commands.

```sh
git lfs install
git clone https://github.com/kjloo/japanese-tutor.git
cd japanese-tutor
git lfs pull
```

In **Terminal 1**, run `make sidecars/run`. Keep it open. In **Terminal 2**,
from the checkout, choose one:

| What to run | Command | Where to open it |
| --- | --- | --- |
| API only | `make server/run LLM_PROVIDER=mlx` | http://localhost:8000/docs |
| API + Vite UI | `make dev LLM_PROVIDER=mlx` | http://localhost:5173 |
| Docker (API + bundled UI) | `make docker/run LLM_PROVIDER=mlx` | http://localhost:8000 |

No separate setup command or `.env` is needed with the defaults. Allow time
for the first model downloads. Check [chat status](http://localhost:8000/api/llm/status)
and [speech status](http://localhost:8000/api/speech/status) for provider
connectivity. If you launched the UI, send a Chat message and try
**TTS → Generate Voice** to verify inference. If the Docker app cannot
reach the host sidecars, see [provider networking](#choosing-an-llm-mode).

- **Ollama or OpenRouter for chat:** Run `make tts-sidecar/run` instead of
  both sidecars and select `LLM_PROVIDER=ollama` or `LLM_PROVIDER=openrouter`
  after [configuring the chat provider](#choosing-an-llm-mode).
- **Linux API or Docker:** Start the sidecars on an Apple Silicon Mac with
  `make sidecars/run MLX_HOST=<Mac-LAN-IP>` on a trusted network. Use the remote
  MLX block in [`.env.example`](.env.example) to point the Linux app at the
  Mac. For voice cloning, see [sharing reference WAVs](#voice-storage).

## Quickstart

**Requirements:** Git with Git LFS and Make. Run `git lfs install` once
before cloning. The dictionary downloads are about 510 MB.

Word-frequency-only mode is the default. No configuration, model servers,
or API keys are needed, and Chat and TTS are disabled in the UI and API.
If you've already configured a provider, pass `LLM_PROVIDER=none` on
the launch command to use word-frequency-only mode instead.

**Fastest setup — Docker** (UI, API, and MongoDB; no host Python or Node).
Requires a running Docker Engine or Docker Desktop with Compose 2.24+.

```sh
git clone https://github.com/kjloo/japanese-tutor.git
cd japanese-tutor
git lfs pull
make docker/run
```

Open **http://localhost:8000**. Stop with `make docker/stop`; it keeps MongoDB
data.

**Local development on macOS or Linux.** The API and UI run on your host;
Docker Compose runs MongoDB on both platforms. Install and start Docker
with Compose 2.24+, and install Python **3.13**, Node.js **24** with npm,
FFmpeg, and C/C++ build tools.

On macOS, install the Xcode Command Line Tools and use Homebrew:

```sh
brew install git-lfs python@3.13 node@24 ffmpeg direnv
export PATH="$(brew --prefix node@24)/bin:$PATH"
```

Add the Node PATH setting to your shell startup file. On Ubuntu, install
`build-essential` and `ffmpeg`; use a version manager for Python and Node
if needed. If you use direnv, enable its [shell hook](https://direnv.net/docs/hook.html).

```sh
git clone https://github.com/kjloo/japanese-tutor.git
cd japanese-tutor
direnv allow   # trust this checkout; optional, never installs dependencies
make setup
make dev
```

If the dictionaries weren't downloaded at clone time, run `git lfs pull`.
This app uses the EDRDG JMdict English dictionary (CC BY-SA 4.0); see
[attribution, license, and rebuild instructions](dictionaries/JMDICT_ATTRIBUTION.md).
Set `PYTHON=/path/to/python3.13` if `python3.13` isn't on your PATH.
Run `make doctor` for a read-only setup report. Its **Setup actions** section
separates what is missing for a minimal run from what is missing for each
optional feature, with the exact Make commands and `.env` variables to use.
The **Summary** checklist at the bottom shows, for Docker and local dev, which
features (word-frequency mining, Anki cards, each chat provider, and TTS) work
now, need action, are blocked, or are off or unavailable. It only checks keys
and listening ports, not whether a model replies.
Follow the `[✗]` or `[FAIL]` steps for your chosen mode. Missing local tools
or dependencies make the command exit nonzero, but don't block Docker if its
prerequisites are ready. `[!]` or `[WARN]` flags advisory items such as a
stopped MongoDB or missing optional configuration. Port checks report
listeners, not app health.

Open **http://localhost:5173** (API docs: http://localhost:8000/docs).
Ctrl-C stops the foreground web processes. For a detached stack, use
`make run` and `make stop`; logs are in `logs/`. `make stop` also stops
MongoDB. Use `make processes` to list running app, sidecar, and Compose
processes for this project, including processes started from another
checkout or worktree. Use `make processes/stop` to stop them all.
The first API start extracts UniDic and can take longer.

**On an M1 or newer Mac?** Follow the [Apple Silicon MLX setup](#apple-silicon-mlx-setup)
to enable local chat, voice descriptions, and audio. The core app does not
need the MLX sidecars.

## Run individual pieces

From the repo root, after fetching the dictionaries where required:

| What you need | Commands | Result |
| --- | --- | --- |
| API without the UI | `make server/run` | API on `127.0.0.1:8000`, with MongoDB started by Compose. No Node needed. |
| Vite UI only | `make client/run` | UI on `localhost:5173`; API and WebSocket requests proxy to `127.0.0.1:8000`. An API at that address is still needed for app features. |
| MongoDB only | `make infra/up` | Starts only MongoDB, on `127.0.0.1:27017` by default. No Python, Node, or dictionaries needed. |
| Container image only | `make docker/build` | Builds the bundled UI/API image without starting services. There is no separate client container. |

To enable model features in either launch mode, select a provider on the
command line or in `.env` (see [Choosing an LLM mode](#choosing-an-llm-mode)).

Use `make help` to discover commands. Stop the Docker app before starting a
local API on the same port. For the Compose stack, use `make docker/logs` to
follow logs and `make docker/stop` to stop it.

Compose builds for the host CPU by default. The Python, Node, and MongoDB
images publish both Linux amd64 and arm64 variants. The local and Compose
quickstarts were smoke-tested on Linux amd64; macOS and a full arm64 app
build still need [end-to-end verification](plans/verify-cross-platform-core-stack.md).
The stack runs without chat, TTS, or Anki; those services are not bundled in
the app image.

### Configuration and data

- Put overrides in a gitignored root `.env` (see [`.env.example`](.env.example)).
  Local Make targets load it into the API; Compose passes it to the app
  container and uses it for Compose settings. Restart the local API or run
  `make docker/run` again after changing it. The optional
  `server/app/resources/config-local.yaml` is also machine-local: it is
  gitignored and excluded from Docker build contexts.
- Compose binds its app and MongoDB ports to loopback by default. Set
  `SERVER_PORT` to change the published Docker app port. To change MongoDB
  credentials, set both `MONGO_USER` and `MONGO_PASSWORD` before creating
  its data volume; changing those settings doesn't update an existing user.
  Don't expose this development stack directly to the internet.
- `server/input/`, `server/output/`, `dictionaries/`, and `server/.ignorelist.json`
  are the canonical paths shared by local runs and Compose. All generated
  files go under `server/output/`: mining results in
  `server/output/mine/<source>/` and TTS MP3s in `server/output/tts/`. The app
  doesn't use a root `input/` or `output/` directory. Both directories are on
  the host, so their contents survive `make docker/stop` and recreating the
  containers.
- Use `make docker/run` to prepare the bind mounts and set the container
  user to match your host user. If rootless Docker maps your user to
  container root, use `APP_USER=0:0 make docker/run` if permissions require
  it. If an older Docker run left root-owned files, restore their ownership
  before switching to local development.
- `make setup` only creates missing paths. It does not migrate files from
  older layouts, so move anything you want to keep by hand. To bring over a
  root `input/` or `output/`, stop the app and run:

  ```bash
  mkdir -p server/input server/output/mine server/output/tts
  mv -n input/* server/input/
  mv -n output/mine/* server/output/mine/
  mv -n output/tts/* server/output/tts/
  ```

  `mv -n` doesn't overwrite, so check the old directories for anything left
  behind. Skip the lines for directories you don't have. Move any other
  results from `server/output/` or `output/` into `mine/<source>/`, loose MP3s
  into `tts/`, and `server/dictionaries/` files into `dictionaries/`.

## Use the features

### Vocabulary mining and subtitles

1. Make one directory per source under `server/input/`. For plain Japanese text,
   use e.g. `server/input/article/article.txt`. For video, put a media file and
   its subtitles side by side, e.g. `server/input/episode/episode.mp4` and
   `server/input/episode/episode.srt` (WebVTT is also accepted). A standalone SRT
   with no matching media in the directory is not discovered.
2. Restart the API so it discovers the new sources. Open **Mine** (`/mine`),
   click **Start**, select the inputs, set the frequency and word filters, and
   click **Process**. Find frequency JSON in
   `server/output/mine/<source>/<source>_sub.json` and extracted audio for video
   occurrences alongside it.
3. To watch with restyled subtitles, choose a video source and click
   **Play Video** instead. If extracted audio needs alignment, add a file
   such as `episode.offset` in that source directory, with a timestamp such
   as `00:00:02.500`. The default offset is zero.

### Word Check and known words

Upgrading an existing checkout? Use the [migration guide](docs/migration-guide.md)
to back up and move your saved voices and legacy ignore list before starting the app.

Enable **Word Check** before processing to review the candidate words. Mark
words you know to exclude them from the results and add them to the MongoDB
ignore list. To seed MongoDB from a file on an uninitialized database,
initialize `server/.ignorelist.json` from
[`server/.ignorelist.example`](server/.ignorelist.example) before starting the
API (once a `word_list` document exists in MongoDB, startup always uses MongoDB
and never re-imports from disk). The ignore-list sync and export
operations are also available in the API docs.

### Anki flashcards

Install AnkiConnect in the Anki desktop app and leave Anki running.

- **Mining:** In **Mine**, open the gear menu and save a Mining configuration
  with a deck, note type, and field mapping. In **Start**, select that
  **Anki Config**, then **Play Video** to use **Create Anki Card**. That
  button creates a sample note with your mapping, not a note for a word
  from the video.
- **TTS:** After generating a clip, open **Export to Anki** in
  **Audio output**. Choose a saved TTS configuration or use
  **Manage Anki configurations** to save one with a deck and note type.
  Map at most one source value to each Anki field; you can reuse it in
  multiple fields. **Set as default for TTS** is optional. The exporter
  automatically prepares suggestions for mapped fields, such as dictionary
  values for the vocab word and furigana. If translation is mapped,
  opening the draft or editing its sentence can send the sentence to the
  configured LLM (including a hosted provider such as OpenRouter) before
  you save the note. Review and edit the draft,
  then choose **Create new card** or **Update existing card**. A duplicate
  never updates a note automatically. To update, select the exact note in
  the saved deck and review the changes before saving; blank and unchanged
  fields and review history are preserved.

The API defaults to `http://localhost:8765` locally and
`http://host.docker.internal:8765` in Compose. Override with
`ANKI_SERVER_URL` locally or `DOCKER_ANKI_SERVER_URL` for Compose.
AnkiConnect must listen on an address reachable from the API. Because `ENV`
defaults to `local`, an optional ignored `server/app/resources/config-local.yaml`
replaces the default YAML when present; if AnkiConnect is running but the API
cannot reach it, check that file for a stale `anki.host` override.

### Choosing an LLM mode

To enable model features, set `LLM_PROVIDER` in the root `.env` or choose
it on the launch command. If unset and no YAML provider is selected, the
app uses `none`. No configuration file needs to be copied.

| Mode | Local command | Setup |
| --- | --- | --- |
| Word frequency only | `make dev LLM_PROVIDER=none` | No model server or API key. Mining stays available; the Chat and TTS UI and API and speech recognition are disabled. |
| MLX | `make dev LLM_PROVIDER=mlx` | Follow the [Apple Silicon MLX setup](#apple-silicon-mlx-setup). Override `LLM_SERVER_URL` if the sidecar isn't at `http://localhost:8080/v1`. |
| Ollama | `make dev LLM_PROVIDER=ollama` | Start Ollama and run `ollama pull qwen3:8b`. Set `OLLAMA_MODEL` for a different pulled tag, or `OLLAMA_SERVER_URL` for a different server (default `http://localhost:11434/v1`). |
| OpenRouter | `make dev LLM_PROVIDER=openrouter` | Put `OPENROUTER_API_KEY` in `.env` and choose a model with `OPENROUTER_MODEL`. Set `OPENROUTER_BASE_URL` only to override `https://openrouter.ai/api/v1`. |

For Compose, substitute `make docker/run LLM_PROVIDER=<mode>`: the app
and database run in Docker, but the providers do not. For MLX and Ollama,
`DOCKER_LLM_SERVER_URL` and `DOCKER_OLLAMA_SERVER_URL` default to
`http://host.docker.internal:8080/v1` and
`http://host.docker.internal:11434/v1`, respectively. Local providers
must listen on an address Docker can reach; use a trusted network.

A command-line selection overrides `.env`, and the environment overrides
YAML `llm.provider`. Only the selected provider's settings are read from
`llm.mlx`, `llm.ollama`, or `llm.openrouter` in YAML; environment overrides
are listed in [`.env.example`](.env.example). Restart to change modes.
Startup rejects unknown providers and missing or invalid settings for
the selected provider but does not wait for model servers. A provider
outage does not switch modes automatically.

With a provider selected, open **Chat** (`/chat`) and send a message.
`/api/llm/status` reports provider availability, but does not guarantee
that the selected model will generate a reply.

#### Apple Silicon MLX setup

Follow the [two-terminal Chat & TTS quickstart](#quickstart-with-chat--tts).
Only the optional MLX sidecars are Mac-native; MongoDB still runs in
Docker Compose. The sidecar targets install `mlx-lm` and `mlx-audio` into
the shared `.direnv/mlx` environment when needed. Chat listens on port
`8080`, audio on `8081`. To run only one sidecar, use `make sidecar/run`
or `make tts-sidecar/run`.

- **16 GB or more of unified memory:** Start with the default
  `mlx-community/Qwen3.5-9B-MLX-4bit` alongside the TTS sidecar.
- **8 GB of unified memory:** Running the 9B model and the TTS sidecar
  together can be tight. Set `LLM_MODEL_NAME=mlx-community/Qwen3-4B-4bit`
  in the root `.env` to use a smaller model in both the sidecar and the API.
  For a one-off override, pass the same `LLM_MODEL_NAME=mlx-community/Qwen3-4B-4bit`
  to both `make sidecars/run` and `make dev LLM_PROVIDER=mlx`. Or
  [set up OpenRouter](#set-up-a-hosted-openrouter-account), run
  `make tts-sidecar/run` for local audio, and use
  `make dev LLM_PROVIDER=openrouter`.

To try it, open **TTS → Generate Voice**, select a language, and enter a
**Vocab word** and **Text to speak**. Click **Suggest voice description**
(the wand next to **Voice description**). The suggestion uses the
configured LLM (port `8080` with MLX) and fills an editable field.
**Generate MP3** uses the separate audio sidecar on port `8081`. Run
`make doctor` to check the MLX environment and see whether those ports
are listening.

#### Set up a hosted OpenRouter account

Create an [OpenRouter API key](https://openrouter.ai/keys) and pick a model ID
from [its catalog](https://openrouter.ai/models). Set these in the root
`.env` (replace both placeholders; never commit the key):

```dotenv
OPENROUTER_API_KEY=<your-key>
OPENROUTER_MODEL=<provider/model>
```

Select `openrouter` as above. No MLX chat sidecar is needed. Chat requests
are sent to OpenRouter and may incur charges. Choose an available model
rather than relying on the repository's default model ID.

### Speech recognition

Speech recognition is off by default. Like Chat and TTS, it is disabled in
word-frequency-only mode, so it needs an `LLM_PROVIDER` other than `none`.
It does not call that provider, so its server and model need not be running.
It runs [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the
API host, so recordings are not sent to a third party.

```bash
make dev LLM_PROVIDER=ollama STT_PROVIDER=faster-whisper
```

Or set `STT_PROVIDER=faster-whisper` in `.env`; Compose reads it too. The
app has no recording screen yet. Send Japanese audio to the API:

```bash
curl -F 'audio=@sample.wav;type=audio/wav' http://localhost:8000/api/speech/transcribe
```

The first transcription downloads the model from Hugging Face.

| Setting | Default | Set it when |
| --- | --- | --- |
| `STT_PROVIDER` | `none` (YAML `stt.provider`) | `faster-whisper` enables recognition when `LLM_PROVIDER` is not `none`. |
| `STT_MODEL` | `small` | You want a different size (`medium` is more accurate and slower) or a local model directory. |
| `STT_DEVICE` | `auto` | You need to force `cpu` or `cuda`. |
| `STT_COMPUTE_TYPE` | `int8` | Your hardware prefers another type, such as `float16` on a GPU. |

### Text-to-speech (TTS)

TTS uses the MLX audio sidecar regardless of the chat provider, except in
`none` mode, which disables both TTS and Chat. On Apple Silicon macOS, keep
`make tts-sidecar/run` running on port `8081`. The Qwen3-TTS models can
download on first use. Open **TTS** (`/tts`) and enter a **Vocab word**
and **Text to speak**. Both modes require a vocab word: it seeds the
output filename, and a local dictionary match appears in the read-only
**Definition** field. Choose a mode:

- **Generate Voice:** Choose a language and describe the voice you want,
  then click **Generate MP3**. No voice profile is needed.
- **Voice Clone:** Clone from a voice profile. A profile has one or more
  moods, and each mood needs its own reference audio (an uncompressed mono or
  stereo WAV up to 3 minutes and 32 MiB) and its transcript. Next to
  **Voice profile**, click **Add voice profile** (+) to create a profile and
  its first mood, or **Edit voice profile** (pencil) to rename the selected
  profile or add or edit one of its moods.

  In the editor, upload the WAV, drag the waveform ends to trim, or drag
  across a section in the middle and click **Remove selection**. Choose
  **Original** or **Edited** and click **Play** to listen, and adjust
  **Clip volume** as needed. **Undo**, **Revert to saved** and the
  **Restore** buttons for removed sections undo audio edits. Type the words
  heard in the edited clip as the transcript, then save the mood. Edits are
  always rendered from the uploaded WAV, so they never stack, and a volume
  that would clip cannot be saved. You can edit profiles without running the
  audio sidecar.

  Use recordings you have permission to clone. Select the profile, mood and
  language, then click **Clone Voice**.

In **Audio output**, play or download the result, or open the
**Export to Anki** pop-out to review a card draft. The MP3 is also saved in
`server/output/tts/`.

#### Voice storage

MongoDB stores clone profile metadata and media keys. The gitignored
`data/voices/` directory stores the local S3 media: avatars, each mood's
`original.wav` (the upload) and `reference.wav` (the edited WAV sent to the
sidecar). Back up both MongoDB and the media directory to keep your
profiles. To bring over profiles from an existing `voices.json`, see the
[migration guide](docs/migration-guide.md).

| Setting | Applies to | Default | Set it when |
| --- | --- | --- | --- |
| `TTS_VOICES_DIR` | Local API (YAML `tts.voices_dir`) | `data/voices/` (relative paths start at the repo root) | You keep profiles elsewhere. Docker fixes it at `/data/voices`, bind-mounted from `./data/voices`. |
| `TTS_REFERENCE_ROOT` | Local API | Unset: the sidecar gets the API's own WAV paths | The sidecar sees the voices directory at another path. |
| `DOCKER_TTS_REFERENCE_ROOT` | API in Docker (passed as `TTS_REFERENCE_ROOT`) | The checkout's `data/voices/` | The sidecar sees another path. Set it in the root `.env` or shell. |

**Legacy voices.** Current versions never read `my_dataset/`; it remains
gitignored so archived recordings are not committed accidentally. To migrate
an old unmigrated dataset, use the pinned
[legacy migration runbook](https://github.com/kjloo/japanese-tutor/blob/e6c20f66ca75880fd6e47f8fd4a11494d7970b13/plans/migrate-legacy-voice-datasets.md)
in a separate checkout or worktree and verify the resulting `data/voices/`
store. Back up any existing voices before moving that store into the current
checkout, and keep the archived source until the migration is verified.
`make doctor` warns when you cannot write to the voices directory, for
example after a container wrote it as root.

**Docker.** `make docker/run` runs the container as your user, so files in
`data/voices/` stay yours. The sidecar opens each WAV at its host path, so
run plain `docker compose` from the checkout root and export
`APP_USER=$(id -u):$(id -g)` to preserve file ownership.

**Remote sidecar.** The sidecar reads reference audio from its own disk.
Copy the voices directory to the sidecar host with the same relative paths
(for example `rsync -a data/voices/ host:/srv/voices/`), then set
`TTS_REFERENCE_ROOT=/srv/voices` for a local API or
`DOCKER_TTS_REFERENCE_ROOT=/srv/voices` for Docker. Copy again after
editing moods. Point the API at the sidecar with `TTS_SERVER_URL` (local)
or `DOCKER_TTS_SERVER_URL` (Compose, default
`http://host.docker.internal:8081/v1`). The MLX Make targets bind to
loopback by default; set `MLX_HOST` to a reachable interface on a trusted
network. See [Choosing an LLM mode](#choosing-an-llm-mode) for chat
provider URLs.

## Development checks

```sh
make server/test
make client/test
```

The full server suite uses ephemeral Testcontainers Docker instances for
MongoDB integration tests, not the Compose data volume. Pytest forces
`ENV=testing`, so a machine-local `config-local.yaml` is not used by local
or CI test runs. See [server/tests/README.md](server/tests/README.md) for
smaller suites.
Optionally, install `pre-commit` and run `make hooks/install`. Hooks run
Ruff, Black, ESLint, and Prettier on matching staged files; re-stage any
auto-fixes. `make quality` runs those hooks against all tracked files.
If you use direnv, `direnv allow` loads `.env` and activates the
Make-managed venv when present. It never installs anything. Component
run, test and lint targets install missing or outdated dependencies
through Make; use `make doctor` to check without installing.

See the [project specification](spec.md) for the architecture and
[AGENTS.md](AGENTS.md) for contributing conventions.

## Planned work

Plans for the Product Engineer (not changes to today's behavior):

- [Verify live OpenRouter inference locally and in Compose](plans/verify-openrouter-setup.md).
- [Verify the cross-platform core stack and live Ollama inference](plans/verify-cross-platform-core-stack.md).
- [Provide a one-of example config for LLM providers](plans/llm-provider-example-config.md).
- Related TTS work: [reduce clipping on short Japanese sentences](plans/fix-last-mora-clipping.md).
- [Japanese language partner chat](plans/language-partner-chat.md).
