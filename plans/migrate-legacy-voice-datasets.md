# Plan: Migrate legacy voice datasets

- **Status:** proposed
- **Created:** 2026-12-18
- **PR:** https://github.com/kjloo/japanese-tutor/pull/57

Migrate and verify voices first, remove automatic startup import second,
and retire the explicit importer third, only after a documented
late-upgrader recovery path exists. The supported `data/voices/` store,
voice editor, and clone API stay in place throughout. This plan covers the
first step; `plans/deprecate-legacy-voice-datasets.md` covers the rest.

## Current state

- On `main`, `VoiceProfileRepository.initialize()` copies legacy
  `my_dataset/train.jsonl` voices only when `voices.json` does not exist
  (during TTS-enabled startup in `lifespan()` or on first repository
  read). Any existing `voices.json`, even an empty one, skips automatic
  import. Normal `docker compose` launches do not mount `my_dataset/`.
- PR #57 keeps startup import and adds an explicit, rerunnable importer
  (`make voices/import`, `python -m app.service.speech.import_legacy_voices`,
  and `VoiceProfileRepository.import_legacy()`) that merges missing valid
  moods into an existing `voices.json` without overwriting matching moods,
  plus `make doctor` advisories for permissions and stale manifests.
- **Caveat:** neither exit code `0` nor a green `make doctor` proves every
  legacy row migrated. Row-level errors warn and skip; `make doctor` only
  compares file timestamps, and `import_legacy()` rewrites `voices.json`
  even when 0 moods are added.

## Runbook

1. **Inventory and back up before writing.**
   - Locate `my_dataset/train.jsonl`, all referenced WAVs, and the actual
     destination store:
     - Local API: `TTS_VOICES_DIR` → YAML `tts.voices_dir` → repo-relative
       `data/voices/`.
     - Docker API: host `./data/voices` mounted at `/data/voices`
       (independent of local overrides).
   - Back up the source (`my_dataset/`) and the destination (`voices.json`
     plus all `original.wav`/`reference.wav` files) separately, outside
     Git. Record checksums of `my_dataset/`.
   - Audit `train.jsonl` rows (`name`, `label`, `audio`, optional `text`):
     flag duplicate keys, missing or invalid WAVs, and blank transcripts
     (an absent `text` is accepted as an empty string).
2. **Stop writers and use a revision containing PR #57.**
   - Stop any local or Docker API instance writing to the target store.
     `VoiceProfileRepository` uses a process-local lock, and writing WAVs
     plus `voices.json` is not a single atomic transaction.
   - Run `make doctor` for setup and permission hints, and independently
     confirm the destination path and ownership (especially for custom
     YAML paths or Docker).
3. **Run the explicit import against the actual target store.**
   - Local: `make voices/import DOCKER=0` (override the interpreter with
     `PYTHON=/path/to/python3.13` if needed).
   - Docker: `make voices/import DOCKER=1` (runs a one-off container
     without MongoDB, mounts `./my_dataset` read-only at
     `/server/my_dataset:ro`, and runs as the caller's UID/GID).
   - Avoid relying on `make voices/import` auto-selection on machines that
     have both local Python 3.13 and Docker; pick the mode that matches
     how the API runs.
4. **Reconcile every source row, not just the imported count.**
   - Classify each row in `train.jsonl` as **imported**, **matched and
     preserved**, **duplicate**, or **skipped (with reason)**.
   - PR #57 matches profiles by deterministic `_legacy_id()` first, then
     exact current name; within a profile it matches moods by
     deterministic mood ID or exact label. Renamed imported profiles and
     relabeled imported moods are preserved via ID; hand-created profiles
     and moods with colliding names or labels are also preserved, so review
     collisions explicitly.
   - Confirm existing IDs, names, labels, transcripts, edit recipes, and
     WAVs are unchanged.
   - Confirm newly imported moods resolve to both `original.wav` and
     `reference.wav` matching the source WAV, and that `my_dataset/`
     checksums are unchanged.
   - Fix skipped or corrupt rows via a working copy or the voice editor,
     never by mutating the original archive.
5. **Verify idempotency and end-to-end playback and cloning.**
   - Rerun the same import command and confirm `0` moods imported and no
     changes to profile records or audio bytes (only the `voices.json`
     mtime updates).
   - Restart the API with the target deployment config and verify:
     - `GET /api/speech/profiles` returns all expected profiles and moods.
     - Reference audio playback works in the UI and API.
     - A real TTS clone succeeds against a representative migrated mood.
       For a remote sidecar, mirror the store's relative paths and set
       `TTS_REFERENCE_ROOT` locally or `DOCKER_TTS_REFERENCE_ROOT` for
       Docker; playback alone does not validate sidecar path mapping.
   - Once signed off, archive `my_dataset/` outside the active checkout
     without deleting it.
6. **Roll back or recover if the import fails.**
   - Before users resume editing: stop writers, preserve the failed
     destination for diagnosis, restore the full pre-import backup, fix
     the root cause (source or permissions), and rerun. Never delete
     `voices.json` to trigger startup import, and never restore
     `voices.json` without its matching WAVs.
   - If edits have resumed: back up the current store first and reconcile
     edits rather than blindly overwriting.

## Exit gate

- All `train.jsonl` rows accounted for and exceptions signed off.
- Original `my_dataset/` and pre-existing voice edits untouched.
- A repeat import adds `0` moods.
- Playback and a real TTS clone pass against the intended local or Docker
  store.
- Pre-rollout verification on disposable fixtures covers: absent
  `my_dataset/`, empty or missing `voices.json`, an existing edited store,
  mixed valid and invalid rows, an unwritable destination, and both local
  and Docker targets, with `make server/test`, `make client/test`, and
  `make quality` passing.
