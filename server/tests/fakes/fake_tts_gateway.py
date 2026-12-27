from app.gateway.speech.tts_gateway import TTSGateway
from app.gateway.speech.tts_synthesis_request import TTSSynthesisRequest


class FakeTTSGateway(TTSGateway):
    def __init__(self, audio: bytes | None = None):
        self.audio = audio
        self.calls: list[TTSSynthesisRequest] = []

    def synthesize(self, request: TTSSynthesisRequest) -> bytes | None:
        self.calls.append(request)
        return self.audio

    def is_available(self) -> bool:
        return True

    def get_provider_info(self) -> dict:
        return {"provider": "fake", "available": self.is_available()}
