# Plan: Local Japanese speech recognition (Stage 1A)

- **Status:** in-progress
- **Created:** 2026-12-27
- **PR:**
- **Upstream:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper); [PR #31](https://github.com/kjloo/japanese-tutor/pull/31) (reference only)

## Problem

A spoken Japanese tutor needs speech-to-text (STT). `main` has no audio
capture or transcription. Stage 1A proves STT on its own, separate from the
text tutor and TTS.

## Design

- `STT_PROVIDER` (`none` default, `faster-whisper`). Recognition stays
  disabled in word-frequency-only mode (`LLM_PROVIDER=none`); otherwise inference is
  independent of the LLM server. Other providers implement `STTProvider`.
- Layers: `transcription_controller` -> `TranscribeForm` ->
  `stt_service` -> `stt_gateway` -> `FasterWhisperProvider`.
- `POST /api/speech/transcribe`, multipart field `audio` in the container
  the browser recorded (WebM, Ogg, MP4; WAV and MP3 also accepted). The
  server decodes it itself; the client never relabels or converts audio.
- Voice activity detection drops silence, so no speech is an explicit error
  rather than hallucinated text.
- Errors carry a `code`: invalid audio, no speech, provider unavailable,
  transcription failure. Microphone errors are reported by the client.
- Client: a reusable `AudioRecorder` and the `transcribeSpeech` API call.
  Speaking happens in Chat; there is no separate page.

## Remaining work

- Mount the recorder in Chat, gated on the `stt` capability.
- A person speaking scripted Japanese into a real microphone in Chat
  (automated proof can only replay recorded human speech).
- Stage 1B (TTS listening check) needs Apple Silicon and is separate work.

## Validation

`make server/test`, `make client/test`, `make quality`, and a transcription of
real Japanese speech through the running API.
