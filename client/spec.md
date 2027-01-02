# Japanese Tutor Client Specification

## Overview
The client is a React 18 + TypeScript single-page application built with Vite.
It talks to the FastAPI server over REST (`/api/*`, proxied in dev) and
Socket.IO for real-time word-check prompts and progress updates.

## Stack
- **Framework**: React 18 + TypeScript (`type: "module"`, strict TypeScript)
- **Build/Dev**: Vite 6 — dev server on `http://localhost:5173`
- **Routing**: React Router 7 (centralized in `src/App.tsx`, lazy routes +
  `Suspense`)
- **HTTP**: axios
- **Realtime**: `socket.io-client`, connecting to the app origin
- **Styling**: CSS Modules per component (`*.module.css`), global `index.css`
- **Testing**: Vitest + Testing Library (`npm test` / `make client/test`)

Single-select dropdowns share a chevron and reserve space for it so long
selected labels truncate before the caret. Multi-selects and listboxes keep
their native appearance.

## Dev proxy
`vite.config.ts` proxies `/api`, `/socket.io` (WebSocket), `/images`, and
`/health` to `http://127.0.0.1:8000`. FastAPI does not mount `/images`.
REST requests, Socket.IO connections,
and the `<video>` stream URL all use the app origin.

## Routes
| Path | Component | Purpose |
|------|-----------|---------|
| `/` | `WelcomeCard` | Landing page headed Japanese Tutor |
| `/mine` | `MineMenu` | Processing hub: pick inputs, run analysis, watch progress |
| `/chat` | `Chat` | Japanese conversation with a separate Tutor study panel |
| `/tts` | `TTS` | Text-to-speech: voice clone + voice design (`/api/speech/*`) |
| `/settings` | `Settings` | Settings categories; opens My Profile by default on desktop |
| `/settings/:section` | `Settings` | One category editor: `profile`, `voice-profiles`, or `anki` |
| `*` | — | "Page not found" |

`App` reads `GET /api/system/capabilities` at startup. The
`optionalFeatures` registry drives the main navigation links, landing-page
buttons, and optional routes. `CapabilityGate` enables a registry entry only
when its capability is true. The main navigation is available on every page,
including while a route loads and on unknown or disabled routes. On desktop,
the sidebar collapses to an icon rail. At widths of 768 px or less, the top
bar opens a slide-out menu that closes on link selection, backdrop click,
or Escape. The Japanese Tutor logo links to Home in both layouts. The browser
tab title is Japanese Tutor, and its favicon uses the same SVG as the
navigation logo.
Navigation always links to Home, Mine, and Settings, shows only enabled
optional features, and marks the matching link as the current page.
Settings remains highlighted on its category routes. Disabled features
also have no landing-page button. Within the running SPA, a
gated route explains that the feature is not configured on the server and links to the
registry entry's setup instructions (the README's **Choosing an LLM mode**
section for Chat and TTS). Unknown routes still show "Page not found".
If the capabilities request fails, the app treats all optional capabilities
as unavailable. Mine and Settings remain available. See Production for direct URL requests
to FastAPI.

## Components
| Component | Role | Server interaction |
|-----------|------|--------------------|
| `NavBar` | Collapsible desktop sidebar and mobile slide-out menu for Home, Mine, Settings, and enabled optional features, with a current-page indicator | — |
| `Settings` | Desktop category list beside one editor; at widths of 768 px or less, tap a category to open its editor and use the Settings back link to return | Learner avatar via Chat's `/api/speech/learner/avatar` endpoints; voice profiles via TTS's `VoiceProfileEditor`; Anki via the same `AnkiCard` used by Mine and the exporter |
| `WelcomeCard` | Landing card linking into the app | — |
| `MineMenu` | Switches between settings, Word Check, Anki, and playback with local state; when Word Check is enabled, waits for the connected socket ID before starting analysis | `POST /api/frequency/process`, Socket.IO `progress`, `word_check_complete` |
| `ProcessSettings` | Lists inputs and submits the selected processing settings | `GET /api/io/inputs`, `GET /api/anki/configs` |
| `WordCheckForm` | Shows each word and accepts answers via buttons or `y`/`n` | Socket.IO `word_check` → emits `word_response` |
| `VideoPlayer` | Plays the first selected source using sanitized styled cues; **Export to Anki** pauses playback and drafts from the active cue, using the selected Mining preset when available | `GET /api/video/stream/{src}`, `POST /api/video/subtitles/{src}`; Anki through the exporter |
| `AnkiCard` | Anki deck and note type browser and configuration editor for TTS, Mining, and Chat | `GET/POST /api/anki/*` |
| `AnkiExporter` | Shared editable draft and explicit Create or Update for TTS, Video Mining, Word Check and Conversation Partner replies | `GET /api/anki/configs`, `POST /api/anki/prepare`, `GET /api/anki/decks/{deck_id}/notes`, `POST /api/anki/decks/{deck_id}/cards`, `PUT /api/anki/decks/{deck_id}/cards/{note_id}` |
| `Chat` | Spoken and typed practice with the Conversation Partner and on-demand Tutor lessons based on selected replies | `POST /api/llm/chat`, `POST /api/llm/explain`, `POST /api/speech/transcribe`, `POST /api/speech/generate` |
| `TTS` | Enter the sentence first, review its translation, and select a vocab word to look up its definition. Both modes require text, a selected word, and a language. Clone also requires a profile and mood; Generate Voice requires a voice description and valid sampling inputs. The pencil and + icons open `VoiceProfileEditor` for the selected profile and mood or for a new profile. Generate, listen, download, or export from one Audio output section. | `POST /api/llm/translate`, `POST /api/speech/words`, `GET /api/speech/definition`, `GET /api/speech/languages`, `GET /api/speech/profiles`, `POST /api/speech/generate`, `POST /api/anki/decks/{id}/cards` |
| `VoiceProfileEditor` | Creates a profile with its first mood, renames a profile, and adds or edits moods in one form: mood name, transcript and reference audio (a WAV is required for a new mood; **Replace WAV** resets its edits). Save stays disabled until the waveform edit is valid. Closing the dialog or switching profile or mood with unsaved changes asks to keep editing or discard. | `/api/speech/profiles/*` |
| `WaveformEditor` | Shows the reference audio waveform from the original WAV. Trim handles can be dragged or moved with arrow keys (0.05 s, Shift 0.5 s); dragging across the waveform selects a middle section to play or remove, and removed sections can be restored. **Set exact times** has numeric trim and selection inputs; the untrimmed end uses the exact WAV duration, matching the input's maximum even for fractional durations. **Clip volume** ranges from -12 to +12 dB and warns when the edit would clip. One player switches between **Original** and **Edited**; Edited playback renders the recipe on the server when Play is clicked. **Undo** (Ctrl/Cmd+Z) and **Revert to saved** change only the audio edits. | `GET /api/speech/profiles/{profile_id}/moods/{mood_id}/audio`, `POST /api/speech/profiles/preview`, `POST /api/speech/profiles/{profile_id}/moods/{mood_id}/preview` |

**Settings** offers **My Profile** (upload, crop, or remove the learner
picture), **Voice Profiles** (manage clone profiles and moods), and **Anki**
(configure exports for TTS, Mining, and Chat). Voice Profiles uses the TTS
capability and shows the same setup instructions as TTS when unavailable.
My Profile and Anki are not gated on Chat or TTS. The editors read the
current data when opened and save to the same APIs as their inline
counterparts; Settings does not maintain a separate copy.
Leaving the Voice Profiles editor using a Settings category link or
the mobile Settings back link asks whether to keep or discard unsaved
voice profile changes.

**Chat** displays a dynamic session title at the top reflecting the active
settings (for example, `Casual Everyday · N5` or `Vocabulary: 忘れ物 · N4`)
alongside a **Session setup** / **Hide setup** toggle and **New Session**.
The hideable **What do you want to practice?** setup panel lets learners pick
a **Mode** (Everyday, Vocabulary, or Grammar), **JLPT Level** (N5–N1), and
**Register** (Casual or Professional), revealing an optional **Target** field
only for Vocabulary and Grammar; when blank, the Conversation Partner chooses
the target.
Setup opens by default on an empty thread, collapses automatically on the
first sent message, and can be toggled at any time. Learners can ask for a
situation or let one develop in the conversation. Each send includes the
thread, excluding local error bubbles. **New Session** clears the conversation
and draft but keeps the conversation settings. The conversation is not persisted.

The **Tutor** / **Hide tutor** header toggle opens or collapses the text-only
study panel, which sits beside the conversation on desktop. Its header shows
a mint-green illustrated AI Tutor badge beside the **Tutor** title. Choose **Study
with Tutor** on any Conversation Partner reply to open the panel, quote
that reply at the top, and request a lesson using the thread up to and
including that reply (excluding local errors). The lesson uses clearly
headed sections for Context, Sentence Breakdown, Grammar, and Words, Slang
& Expressions; sections without content are omitted. Each sentence, grammar
note, and expression is shown in a separate boxed card for easy scanning.
Readings that are empty or repeat the source text (ignoring whitespace and
punctuation) are hidden. The notes include in-context explanations of
interjections, onomatopoeia, and media or cultural references when present.
Failed requests can be retried. Continuing Chat or hiding the
panel preserves the selection and the in-memory cache of lessons for this
session. **New Session** clears the selection and cached lessons.

The header identifies the active **Conversation Partner**. Session setup
defaults to a named **Generated voice**. The first spoken reply creates
one temporary reference from its voice description; every spoken reply
for that partner clones the same reference. **New voice** or **New Session**
chooses a different generated partner and reference. Learners
can instead choose a **Saved clone profile** and its mood. Each turn sends
the partner's Japanese name. Each reply keeps the voice settings active when it was
requested. If the temporary reference expires, start a new voice or
session; playback does not silently substitute a different voice.
Saved clones require an English name in Latin letters (e.g. Kyoko) and a
Japanese name in hiragana, katakana or kanji (e.g. きょうこ or 京子). Neither
field accepts spaces, punctuation, numbers or symbols. Incomplete
profiles cannot be used in Chat or clone generation. Voice Profiles opens
them for repair with both examples and keeps their moods and recordings.
Learners can upload, replace or remove their picture from Session setup. In
the voice profile editor, select the camera on the picture beside the clone's
name to upload or replace it, or use the remove button. Chat shows the
learner's picture beside their messages and the clone's picture beside its
replies. Generated voices and missing pictures use initials. The clone picture
preview uses the Japanese name when present, otherwise the English name.
Choose a PNG, JPEG, WebP or GIF up to 5 MiB, then drag to position the photo
and scroll or pinch over the 1:1 circular preview to zoom. With the preview
focused, arrow keys move the photo and + or − zoom. Cancel leaves the existing
picture unchanged. Save crop uploads the visible square as a static PNG up
to 512 × 512 pixels; the avatar displays it as a circle.

When the `stt` capability is on, a compact microphone icon button sits inside
the message box. Clicking it — or pressing `Alt+M` anywhere in Chat, or
`Space` when focus is outside inputs and buttons — starts or stops recording;
`Escape` cancels an active recording without sending. While listening, a
status bar above the message box shows live listening feedback with an elapsed
timer and a **Cancel** button. Completed transcripts are sent as the learner's
message without editing, leaving any typed draft alone. Every Conversation Partner reply has
a `TutorReplyPlayer`, which uses the selected generated or cloned voice, and
the newest one plays when it arrives. Reply audio pauses, and does not start,
while recording. Compact play/pause and download icons sit alongside
**Study with Tutor**, with labels on hover and keyboard focus. Once a reply's
audio exists, **Download audio** saves that same MP3 without generating it again.

`AudioRecorder` (used by `Chat`) renders a compact microphone/stop icon button,
exposes imperative `toggle` and `cancel` controls, records with `MediaRecorder`
in the first supported of WebM/Opus, WebM, MP4, or Ogg/Opus, stops after 60
seconds, tracks elapsed seconds, releases the microphone when recording ends,
is cancelled, or unmounts, and reports denied or missing microphones,
unsupported browsers, and empty recordings. `transcribeSpeech` in
`src/api/speech` uploads the recording to `POST /api/speech/transcribe`; the
server reports whether that route is available as the `stt` capability.

In both TTS modes, **Text to speak** is the first field. Entering a sentence
starts independent, debounced translation and vocab requests; editing the
sentence cancels stale requests. **Translation** is read-only and shows a
status while pending or if unavailable. **Vocab word** lists the sentence's
unique content words in order, keeps the current selection if it is still
available, or defaults to the first word. Selecting a word looks up its
ordered English dictionary senses from local JMdict and selects the first
one by default. Editing the sentence keeps the chosen senses if the selected
word is still available. When there are multiple senses, open **Dictionary senses**
to choose which appear in the read-only **Definition** preview below. The
dropdown stays open while you check or uncheck senses. Close it with the
trigger, a click outside, or Escape. One sense appears as
plain text; multiple senses appear on separate lines in dictionary order,
each followed by its original number in parentheses. Clearing
the sentence also clears the translation, word options, selection, and
definition. A translation or definition failure does not prevent generation.
Generation needs either a selected word or a completed search that found no
vocab words.

**Copy with furigana** beside **Text to speak** uses
`POST /api/speech/furigana` to copy Japanese text with bracketed hiragana
readings. Input whitespace is removed, and one ASCII space is inserted
before each furigana block except at the start of the result. Copy leaves the
original field unchanged, is disabled for blank text or while copying, and
reports success or failure beside the field.

Generating a clip in either mode makes no additional translation or Anki
requests. Clone audio is named using the voice profile, selected vocab word,
and an instance counter. If there is no vocab word, the filename uses the
language instead.
Open **Export to Anki** next to the download link to start a draft in a
pop-out dialog. The draft shows the sentence audio filename only if
`sentence_audio` is mapped, and an editable sentence only if `sentence`
is mapped. Close it with the close button, Escape, or by clicking outside
it. Closing discards unsaved draft edits but leaves the generated clip
available on the TTS page. The vocab word used to generate the clip seeds
the mapped draft and the editable Update note search. The definition selected
when generating the clip, including line breaks and numbering, seeds the
mapped definition. If the lookup was still pending, the draft uses the
completed selection only if it is for the clip's word. The learner still
selects the exact note before saving. After a configuration
loads, the exporter prepares suggestions for mapped furigana, translation,
dictionary values, or word audio, or to find a vocabulary word for Update.
Preparation uses
the vocab word (or the first candidate when no word was provided) and
requests English translation from the configured LLM only if translation
is mapped. Editing a nonblank sentence debounces preparation without
regenerating the sentence audio. **Word from sentence** changes untouched
dictionary values to those of the chosen word. An inflected verb selection
uses the base form for word fields and generated word audio, while the
sentence and Conjugation retain the written form. Standalone
non-conjugating words such as nouns use their unchanged spelling in Conjugation.
Preparation preserves manual edits and deliberate blanks. Mapped text values
remain editable, including when translation or lookup is unavailable.
Conjugation and pitch accent are filled from UniDic when present. Choose a
saved TTS configuration or use **Manage Anki configurations** to choose an Anki deck
and note type, then select one source value per destination field. Saving
refreshes the export configuration list. **Set as default** in the settings
gear saves one default mapping per source. The shared `AnkiExporter` accepts
`tts`, `mining` or `chat`. It selects the originating mode's requested
preset if available, otherwise that mode's default, for both Create and
Update. When neither is available, the learner must choose a preset.
An explicitly chosen preset stays selected while it remains available,
including after refreshing settings or reopening the same exporter.
The popup centers its title, keeps the description and form labels left-aligned,
and places the configuration picker and its settings gear below the description.
The close icon stays in the upper-right corner in every mode. Long text such
as error URLs wraps within the dialog without pushing either control out of
view. On narrow screens, single-row draft fields expand when their values wrap.
Mining's Process Settings also ask the learner to choose if there is no default.
Video Mining drafts from the active
subtitle. Word Check provides the selected word and its dictionary values
without requiring a sentence. Conversation Partner replies provide their
text plus any generated recording and loaded Tutor context. The draft
shows only mapped outputs and which
Anki fields receive them. **Create new card** is the default, and a
duplicate shows a conflict without updating the existing note.
**Find matching card to update** opens Update mode and searches the selected
deck using the prepared base vocab word or, if none was provided, the first
non-blank mapped value from the draft. It keeps all
draft edits and leaves the note selection empty, even for one match.
The exporter displays the full target deck from the mapping. Choosing
**Update existing card** automatically searches that deck once the base vocab
word or other search term is available. When the prepared word has a
reading, lookup only shows notes with that exact reading. Choosing
another vocabulary word replaces any manually entered search and
searches with the new word; switching mappings searches the new deck.
Sentence edits keep the selected note and skipped fields when the
prepared word and reading stay the same. Search
includes the configured note-type ID so the server filters before limiting
results. A note-type rename in Anki does not hide matches for that ID;
updates use the selected note's current type name. Edit the query and use
**Find notes** to narrow the
search. Pick a specific note of the configured type; presets never remember
a target. In **Review changes**, click or tap a mapped Anki field's name to
include or skip it. Bold names are included; crossed-out names are skipped.
Filled drafts, including attached recordings, start included unless they
would replace a nonblank field mapped to the vocabulary word (`kanji`).
Those fields are locked on Update; a blank key can be filled. Blank drafts
are muted and cannot be selected until filled. Skipping a field preserves
its saved value, even when another field uses the same draft value. Skip
choices survive draft edits but reset when choosing another note or
configuration. The exporter compares
draft values against the note's full saved values and sends only enabled,
filled fields whose values differ. HTML line breaks in saved definitions are
equivalent to newlines in the draft. With no changes, Update is disabled.
The exporter shows the selected note's ID and current fields alongside a
before-and-after review of the fields to be updated. Blank and unchanged
fields, untouched recordings, and review history are preserved. An enabled
recording replaces any existing reference in its mapped field; **Clear draft
audio** leaves that field blank without deleting the source clip. After a
successful update, the preview shows the saved values without another
search, and an uploaded recording is cleared
from the draft to prevent re-upload. The note stays selected. Export reports
the note ID or an error. Sentence audio is the original clip. If word audio
is mapped, TTS generates a separate clip for the selected word using the
voice settings of the original clip. **Clear draft word audio** leaves
the word recording unchanged on Update without affecting sentence audio.
Word audio stays blank when a word, voice, or provider is unavailable;
the sentence clip is never used as a substitute. The mining form
continues to list only mining configurations.

The **Voice mode** selector switches between **Voice Clone** and **Generate
Voice**. The active choice has a check and a green outline, and help below
the selector describes what the selected mode uses.

In **Generate Voice** only, **Suggest voice description** uses **Text to
speak** and the selected **Language** to fill the editable **Voice description** field via
`POST /api/llm/describe`. It is disabled for blank text and
while a suggestion is pending. A result that arrives after the text,
language, description or mode changed is discarded, and failures show next to
the field. It does not generate audio or change clone voice profiles.

## API Layer (`src/api/`)
- `src/api/client.ts` provides the shared axios instance (`httpClient`),
  `ApiError` / `toApiError` error normalization, `buildApiPath` /
  `createDomainClient(domain)` enforcing `/api/<domain>/<resource>` URLs and
  HTTP verb helpers (`get`, `post`, `put`, `delete`), and `fetchBlob`.
- Domain modules live under `src/api/<domain>/index.ts`, mirroring the server
  controllers (`anki`, `frequency`, `io`, `llm`, `speech`, `system`, `video`,
  `word`). Components import from `src/api/<domain>` instead of calling
  `axios` directly.

## Conventions
- Components use shared styles or a colocated `<Name>.module.css`.
- Routes are defined in `App.tsx` only — no nested routers; lazy imports are
  wrapped in a `Suspense` boundary.
- Type declarations live in `src/types/` and `src/declarations.d.ts`.
- Each test lives in the `__tests__/` directory next to the file it tests
  and is named after it (`src/App.tsx` -> `src/__tests__/App.test.tsx`);
  external modules (e.g. `socket.io-client`) are mocked via `vi.mock`.
  Full rules are in the `node-client-helper` skill
  (`.claude/skills/node-client-helper/SKILL.md`).
- Lint/format: `make client/lint` (ESLint) / `make client/format` (Prettier).

## Production
`npm run build` type-checks with `tsc` and bundles to `dist/` with Vite.
The Docker image copies it to `/app/static`. FastAPI serves bundles at
`/assets` and `index.html` at `/`, `/mine`, `/settings`, and the three
Settings category routes; it serves `/chat` and `/tts` only when model
features are enabled. Direct requests for disabled
optional routes and unknown paths return a server 404, not the SPA message.
