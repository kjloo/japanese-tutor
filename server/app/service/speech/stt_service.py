import time

from app.gateway.speech import stt_gateway
from app.model.speech.transcription import (
    TRANSCRIPTION_LANGUAGE,
    TranscriptionError,
    TranscriptionErrorCode,
)
from app.module.config_module import config
from app.module.logging_module import logger


def transcribe(audio: bytes, media_type: str) -> dict:
    """
    Transcribe a recording of Japanese speech.

    :raises TranscriptionError: If no speech is found or transcription fails.
    """
    started = time.perf_counter()
    result = stt_gateway.transcribe(audio, media_type)
    latency_ms = round((time.perf_counter() - started) * 1000)
    logger.info(
        f"Transcribed {result.duration:.1f}s of {media_type} audio in {latency_ms}ms"
    )

    if not result.text:
        raise TranscriptionError(
            TranscriptionErrorCode.NO_SPEECH,
            "No speech was detected. Check your microphone and try again.",
        )

    return {
        "text": result.text,
        "language": TRANSCRIPTION_LANGUAGE,
        "duration": result.duration,
        "latency_ms": latency_ms,
        "provider": stt_gateway.get_provider_name(),
        "model": config.STT_CONFIG.model,
    }
