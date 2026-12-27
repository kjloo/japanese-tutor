import io
from threading import Lock

from app.gateway.speech.stt_provider import STTProvider
from app.model.speech.transcription import (
    TRANSCRIPTION_LANGUAGE,
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)
from app.module.config.stt_config import STTProviderType
from app.module.logging_module import logger

SAMPLE_RATE = 16000
MAX_AUDIO_SECONDS = 120


class FasterWhisperProvider(STTProvider):
    """
    Local STT with faster-whisper. The model loads on the first request,
    downloading it if it is not cached.

    faster_whisper is imported lazily so a broken install surfaces as an
    unavailable provider instead of stopping the app.
    """

    def __init__(self, model: str, device: str, compute_type: str):
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._lock = Lock()

    def _load_model(self):
        with self._lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel

                    self._model = WhisperModel(
                        self.model_name,
                        device=self.device,
                        compute_type=self.compute_type,
                    )
                except Exception as e:
                    logger.error(f"faster-whisper model load failed: {e!s}")
                    raise TranscriptionError(
                        TranscriptionErrorCode.PROVIDER_UNAVAILABLE,
                        "Speech recognition is unavailable: the faster-whisper "
                        "model could not be loaded. Check the server log.",
                    ) from e
            return self._model

    def transcribe(self, audio: bytes, media_type: str) -> Transcription:
        model = self._load_model()

        from faster_whisper.audio import decode_audio

        try:
            samples = decode_audio(io.BytesIO(audio), sampling_rate=SAMPLE_RATE)
        except Exception as e:
            logger.warning(f"Could not decode {media_type} upload: {e!s}")
            raise TranscriptionError(
                TranscriptionErrorCode.INVALID_AUDIO,
                "The audio could not be decoded.",
            ) from e

        duration = len(samples) / SAMPLE_RATE
        if duration > MAX_AUDIO_SECONDS:
            raise TranscriptionError(
                TranscriptionErrorCode.AUDIO_TOO_LONG,
                f"Recordings are limited to {MAX_AUDIO_SECONDS} seconds.",
            )

        try:
            segments, _ = model.transcribe(
                samples,
                language=TRANSCRIPTION_LANGUAGE,
                # Without it Whisper invents sentences for silent audio.
                vad_filter=True,
                condition_on_previous_text=False,
            )
            # Segments are lazy: inference runs while they are consumed.
            text = "".join(segment.text for segment in segments).strip()
        except Exception as e:
            logger.error(f"faster-whisper transcription failed: {e!s}")
            raise TranscriptionError(
                TranscriptionErrorCode.TRANSCRIPTION_FAILED, "Transcription failed."
            ) from e

        return Transcription(text=text, duration=duration)

    def get_provider_name(self) -> str:
        return STTProviderType.FASTER_WHISPER
