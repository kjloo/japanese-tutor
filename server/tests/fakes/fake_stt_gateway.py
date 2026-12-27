from app.gateway.speech.stt_gateway import STTGateway
from app.model.speech.transcription import Transcription, TranscriptionError


class FakeSTTGateway(STTGateway):
    def __init__(self, outcome: Transcription | TranscriptionError):
        self.outcome = outcome
        self.calls: list[tuple[bytes, str]] = []

    def transcribe(self, audio: bytes, media_type: str) -> Transcription:
        self.calls.append((audio, media_type))
        if isinstance(self.outcome, TranscriptionError):
            raise self.outcome
        return self.outcome

    def get_provider_name(self) -> str:
        return "fake"
