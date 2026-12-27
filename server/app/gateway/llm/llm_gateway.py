from app.module.config.llm_config import LLMProviderType
from app.module.llm_module import llm_config, llm_provider
from app.module.logging_module import logger

_MLX_TUTOR_MAX_TEMPERATURE = 0.3


def generate(prompt: str, system_prompt: str, max_tokens: int) -> str | None:
    """
    Generate text using the configured LLM provider.

    :param prompt: The user's prompt.
    :param system_prompt: The system prompt to set context.
    :param max_tokens: Maximum tokens to generate.
    :return: Generated text or None if failed.
    """
    if llm_provider is None:
        return None
    logger.debug(f"LLM Gateway: Generating with prompt: {prompt[:50]}...")
    response = llm_provider.generate(prompt, system_prompt, max_tokens)
    if response:
        logger.debug(f"LLM Gateway: Response: {response[:50]}...")
    return response


def chat(messages: list[dict[str, str]], max_tokens: int) -> str | None:
    if llm_provider is None:
        return None
    if llm_config.provider is LLMProviderType.MLX:
        return llm_provider.chat(
            messages,
            max_tokens,
            temperature=min(llm_config.temperature, _MLX_TUTOR_MAX_TEMPERATURE),
        )
    return llm_provider.chat(messages, max_tokens)


def is_available() -> bool:
    """
    Check if the LLM provider is available and responding.

    :return: True if the provider is responsive, False otherwise.
    """
    return llm_provider is not None and llm_provider.is_loaded()


def get_provider_info() -> dict:
    """
    Get information about the configured LLM provider.

    :return: Dictionary with provider information.
    """
    return {
        "provider": llm_config.provider,
        "available": is_available(),
        "config": {
            "temperature": llm_config.temperature,
            "max_tokens": llm_config.max_tokens,
            "timeout": llm_config.timeout,
        },
    }
