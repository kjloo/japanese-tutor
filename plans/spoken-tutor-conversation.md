# Plan: Spoken tutor conversation (Stage 3A)

- **Status:** in-progress
- **Created:** 2026-12-27
- **PR:**

## Problem

Speech recognition, the multi-turn text tutor and the reply player exist but
are not connected, so there is no spoken conversation.

## Design

- `Chat` records with `AudioRecorder` when the `stt` capability is on,
  transcribes, and sends the transcript as the next learner turn.
- Each tutor reply has a `TutorReplyPlayer`; the newest one plays on arrival and
  its generated MP3 can be downloaded.
- Reply audio pauses, and does not start, while the microphone is recording.
- No new server API: `/api/speech/transcribe`, `/api/llm/chat` and
  `/api/speech/generate` are used as they are.

## Validation

Three consecutive spoken exchanges with real STT, LLM and TTS providers,
keeping audio, transcripts and latency.
