from app.gateway.llm.llm_gateway import LLMGateway
from app.gateway.llm.llm_message import LLMMessage
from app.gateway.llm.llm_provider import LLMProvider
from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.gateway.llm.llm_provider_settings import LLMProviderSettings
from app.module.config.llm_config import LLMConfig, LLMProviderType
from app.module.logging_module import logger

_MLX_TUTOR_MAX_TEMPERATURE = 0.3


class ConfiguredLLMGateway(LLMGateway):
    def __init__(self, provider: LLMProvider | None, config: LLMConfig):
        self._provider = provider
        self._config = config

    def generate(self, prompt: str, system_prompt: str, max_tokens: int) -> str | None:
        if self._provider is None:
            return None
        logger.debug("LLM Gateway: Generating with prompt: %s...", prompt[:50])
        response = self._provider.generate(prompt, system_prompt, max_tokens)
        if response:
            logger.debug("LLM Gateway: Response: %s...", response[:50])
        return response

    def chat(self, messages: list[LLMMessage], max_tokens: int) -> str | None:
        if self._provider is None:
            return None
        payload = [{"role": msg.role, "content": msg.content} for msg in messages]
        if self._config.provider is LLMProviderType.MLX:
            return self._provider.chat(
                payload,
                max_tokens,
                temperature=min(self._config.temperature, _MLX_TUTOR_MAX_TEMPERATURE),
            )
        return self._provider.chat(payload, max_tokens)

    def is_available(self) -> bool:
        return self._provider is not None and self._provider.is_loaded()

    def get_provider_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            provider=self._config.provider,
            available=self.is_available(),
            config=LLMProviderSettings(
                temperature=self._config.temperature,
                max_tokens=self._config.max_tokens,
                timeout=self._config.timeout,
            ),
        )
