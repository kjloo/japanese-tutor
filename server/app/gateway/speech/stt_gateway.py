from app.model.speech.transcription import (
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)
from app.module.stt_module import stt_provider


def _provider():
    if stt_provider is None:
        raise TranscriptionError(
            TranscriptionErrorCode.PROVIDER_UNAVAILABLE,
            "Speech recognition is not configured. Set STT_PROVIDER.",
        )
    return stt_provider


def transcribe(audio: bytes, media_type: str) -> Transcription:
    """
    Transcribe Japanese speech with the configured STT provider.

    :raises TranscriptionError: If the audio or the provider is unusable.
    """
    return _provider().transcribe(audio, media_type)


def get_provider_name() -> str:
    return _provider().get_provider_name()
