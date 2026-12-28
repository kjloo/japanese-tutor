from abc import ABC, abstractmethod

from app.model.speech.transcription import Transcription
from app.module import stt_module

stt_provider = stt_module.stt_provider


class STTGateway(ABC):
    @abstractmethod
    def transcribe(self, audio: bytes, media_type: str) -> Transcription:
        pass

    @abstractmethod
    def get_provider_name(self) -> str:
        pass


def _default_gateway() -> STTGateway:
    from app.gateway.speech.configured_stt_gateway import ConfiguredSTTGateway
    from app.module.gateway_module import stt_gateway

    if stt_provider is not stt_module.stt_provider:
        return ConfiguredSTTGateway(stt_provider)
    return stt_gateway


def transcribe(audio: bytes, media_type: str) -> Transcription:
    return _default_gateway().transcribe(audio, media_type)


def get_provider_name() -> str:
    return _default_gateway().get_provider_name()
