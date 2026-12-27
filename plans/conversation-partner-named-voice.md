# Plan: Give each Conversation Partner a named voice

- **Status:** in-progress
- **Created:** 2026-12-27

Assign each conversation a named generated voice or a saved clone and keep
the spoken voice and Japanese self-introduction aligned across replies.

1. Require letters-only English and Japanese names in their respective
   scripts for saved clones. Keep incomplete profiles and their recordings editable, but
   block playback as a clone until their names are repaired.
2. Give chat session setup a voice picker and send the active Japanese
   identity to the tutor while passing its matching voice to reply playback.
3. Cover both paths, legacy profiles and validation in unit and functional
   tests. On desktop, check that each path keeps its name and voice across
   multiple replies, and listen to real sidecar audio for consistency.
4. Let learners save a local avatar for themselves and for each saved
   clone. Share the upload validation and transformation, and store static
   images fitted proportionally within 512 × 512 pixels. Show previews,
   removal controls and per-message avatar fallbacks. Verify both photo
   paths with oversized valid images and invalid inputs.
5. Create one temporary VoiceDesign reference WAV per generated Chat voice.
   Clone that reference for subsequent replies, isolate it from saved
   profiles, and verify a matching two-reply desktop and audio capture
   with speech input enabled.
6. Recheck an existing clone repaired in the editor alongside the merged
   Tutor panel; both name examples must be readable at desktop size.
