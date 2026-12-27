from app.gateway.llm.llm_provider import LLMProvider
from app.gateway.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.module.config.llm_config import LLMConfig, LLMProviderType
from app.module.config_module import config
from app.module.logging_module import logger

# LLM configuration and provider
llm_config = config.LLM_CONFIG


def _create_llm_provider(settings: LLMConfig) -> LLMProvider | None:
    if not settings.model_features_enabled:
        return None

    return OpenAICompatibleProvider(
        name=settings.provider,
        base_url=settings.base_url,
        model=settings.model,
        temperature=settings.temperature,
        timeout=settings.timeout,
        api_key=settings.api_key,
        chat_template_kwargs=(
            {"enable_thinking": False}
            if settings.provider is LLMProviderType.MLX
            else None
        ),
    )


llm_provider = _create_llm_provider(llm_config)
logger.info("Configured LLM provider: %s", llm_config.provider)
