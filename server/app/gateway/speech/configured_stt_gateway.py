from app.gateway.speech.stt_gateway import STTGateway
from app.gateway.speech.stt_provider import STTProvider
from app.model.speech.transcription import (
    Transcription,
    TranscriptionError,
    TranscriptionErrorCode,
)


class ConfiguredSTTGateway(STTGateway):
    def __init__(self, provider: STTProvider | None):
        self._provider = provider

    def _require_provider(self) -> STTProvider:
        if self._provider is None:
            raise TranscriptionError(
                TranscriptionErrorCode.PROVIDER_UNAVAILABLE,
                "Speech recognition is not configured. Set STT_PROVIDER.",
            )
        return self._provider

    def transcribe(self, audio: bytes, media_type: str) -> Transcription:
        return self._require_provider().transcribe(audio, media_type)

    def get_provider_name(self) -> str:
        return self._require_provider().get_provider_name()
