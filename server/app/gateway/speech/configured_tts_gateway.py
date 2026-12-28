from app.gateway.speech.tts_gateway import TTSGateway
from app.gateway.speech.tts_provider import TTSProvider
from app.gateway.speech.tts_synthesis_request import TTSSynthesisRequest
from app.module.config.tts_config import TTSConfig
from app.module.logging_module import logger


class ConfiguredTTSGateway(TTSGateway):
    def __init__(self, provider: TTSProvider, config: TTSConfig):
        self._provider = provider
        self._config = config

    def synthesize(self, request: TTSSynthesisRequest) -> bytes | None:
        model = {
            "clone": self._config.clone_model,
            "generate": self._config.design_model,
        }[request.mode]
        fields = {
            "instruct": request.instruct,
            "ref_audio": request.reference_audio,
            "ref_text": request.reference_text,
            "temperature": request.temperature,
            "top_k": request.top_k,
            "top_p": request.top_p,
            "repetition_penalty": request.repetition_penalty,
            "max_tokens": request.max_tokens,
        }
        return self.synthesize_legacy(
            {
                "model": model,
                "input": request.text,
                "lang_code": request.language,
                "response_format": request.response_format,
                **{key: value for key, value in fields.items() if value is not None},
            }
        )

    def synthesize_legacy(self, payload: dict) -> bytes | None:
        logger.debug("TTS Gateway: Generating speech...")
        audio = self._provider.generate_speech(payload)
        if audio:
            logger.debug("TTS Gateway: Received %s bytes of audio", len(audio))
        return audio

    def is_available(self) -> bool:
        return self._provider.is_loaded()

    def get_provider_info(self) -> dict:
        return {
            "provider": self._provider.get_provider_name(),
            "available": self.is_available(),
            "config": {
                "clone_model": self._config.clone_model,
                "design_model": self._config.design_model,
                "timeout": self._config.timeout,
            },
        }
