# Plan: Deprecate legacy voice dataset code

- **Status:** proposed
- **Created:** 2026-12-18
- **PR:** https://github.com/kjloo/japanese-tutor/pull/57

Remove automatic startup import of `my_dataset/train.jsonl` first, then
retire the explicit importer from PR #57, only after the migration in
`plans/migrate-legacy-voice-datasets.md` passes its exit gate and a
late-upgrader recovery path exists. The `data/voices/` store, voice editor,
and clone API stay in place throughout.

## Phase 1: Announce the migration window

- Merge and tag a release (or publish an immutable commit or tag)
  containing PR #57 with verified local and Docker import docs.
- Announce that automatic startup import will be removed first, and keep
  the explicit importer for at least one published release before removing
  it.
- Document in release notes: source and destination paths, backup and
  verification steps, the exact pinned revision late upgraders can use,
  and that the `make doctor` legacy advisory is a timestamp hint rather
  than proof of completeness (keep `voices_writable()` separate).

## Phase 2: Remove automatic startup import

- Update `VoiceProfileRepository.initialize()` to create an empty
  `voices.json` only if absent, without reading `my_dataset/`.
- Keep the `lifespan()` call and lazy initialization for normal store
  setup; keep `import_legacy()`, `import_legacy_voices.py`, the
  `make voices/import*` targets, and the `make doctor` legacy advisory
  during this phase.
- Update `README.md`, `AGENTS.md`, `spec.md`, and `server/spec.md` in the
  same PR to document explicit-only migration.
- Update tests to verify that startup and the first profile read ignore a
  populated `my_dataset/`, that explicit `import_legacy()` still migrates
  it, and that existing `voices.json` and WAVs remain intact. No manifest
  schema, ID, or API changes.

## Phase 3: Retire the explicit importer

Proceed only after known migrations pass the migration exit gate, the
announced window has elapsed, and the pinned late-upgrader recovery path
has been exercised.

| Area | Remove | Keep |
| --- | --- | --- |
| `server/app/module/config/tts_config.py` | `TTSConfig.legacy_dataset` | `voices_dir`, `reference_root`, current TTS config |
| `server/app/service/speech/voice_profile_repository.py` | Legacy constructor arg, `LEGACY_ERRORS`, `_legacy_id()`, `_legacy_moods()`, `_merge_legacy()`, `import_legacy()`, unused imports | `voices.json` schema, stored models, existing IDs, atomic writes, path containment, upload/edit/lookup, empty-store `initialize()` |
| `server/app/service/speech/import_legacy_voices.py` and `Makefile` | CLI module; `voices/import`, `voices/import/local`, `voices/import/docker` (plus `.PHONY` entries and the one-off `/server/my_dataset:ro` mount) | `data/setup`, regular Docker targets, caller UID/GID defaults, Compose voices bind mount |
| `scripts/doctor.sh` | `legacy_imported()` and the `train.jsonl` advisory | `voices_writable()` and all other checks |
| Tests and docs | `test_import_legacy_voices.py`, legacy-importer tests in `test_voice_profile_repository.py` and `test_doctor.py`, legacy fixture wiring in `conftest.py`, current-version import docs | Current-store and permissions tests; link to the pinned late-upgrader runbook |
| `.gitignore` | Nothing | Keep `my_dataset/` and `data/` ignored so archived recordings are not accidentally committed |

No changes are needed to `client/`, the `/api/speech/profiles` contract,
sidecars, `Dockerfile`, or `docker-compose.yml`. Removal must never delete
or modify `my_dataset/` or rewrite existing `voices.json` or IDs.

## Exit gate

- Verify (1) a fresh install, (2) an upgrade with migrated and edited
  profiles, and (3) an upgrade with an unimported `my_dataset/` present,
  proving it is neither read nor modified and that the pinned importer
  from Phase 1 can still recover it into a backed-up store.
- Verify `/api/speech/profiles`, playback, editing, cloning, and the
  `make doctor` `voices_writable()` warning.
- Run `make server/test`, `make client/test`, and `make quality`.
- If removal regresses an upgrade, revert the removal PR without touching
  the voice store.
