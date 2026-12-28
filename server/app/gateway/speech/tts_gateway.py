from abc import ABC, abstractmethod

from app.gateway.speech.tts_synthesis_request import TTSSynthesisRequest
from app.module import tts_module

tts_provider = tts_module.tts_provider
tts_config = tts_module.tts_config


class TTSGateway(ABC):
    @abstractmethod
    def synthesize(self, request: TTSSynthesisRequest) -> bytes | None:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass

    @abstractmethod
    def get_provider_info(self) -> dict:
        pass


def _default_gateway() -> TTSGateway:
    from app.gateway.speech.configured_tts_gateway import ConfiguredTTSGateway
    from app.module.gateway_module import tts_gateway

    if (
        tts_provider is not tts_module.tts_provider
        or tts_config is not tts_module.tts_config
    ):
        return ConfiguredTTSGateway(tts_provider, tts_config)
    return tts_gateway


def generate_speech(speech_request: TTSSynthesisRequest | dict) -> bytes | None:
    from app.gateway.speech.configured_tts_gateway import ConfiguredTTSGateway

    gateway = _default_gateway()
    if isinstance(speech_request, TTSSynthesisRequest):
        return gateway.synthesize(speech_request)
    if isinstance(gateway, ConfiguredTTSGateway):
        return gateway.synthesize_legacy(speech_request)
    raise TypeError("Use TTSSynthesisRequest with an alternate TTS gateway.")


def is_available() -> bool:
    return _default_gateway().is_available()


def get_provider_info() -> dict:
    return _default_gateway().get_provider_info()
