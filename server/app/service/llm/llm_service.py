from app.gateway.llm import llm_gateway
from app.gateway.llm.llm_gateway import LLMGateway
from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.module.logging_module import logger
from app.util.exceptions import ServiceError


class LLMService:
    def __init__(self, gateway: LLMGateway | None = None):
        self._gateway = gateway

    @property
    def gateway(self):
        return self._gateway if self._gateway is not None else llm_gateway

    def prompt_llm(self, user_prompt: str, system_prompt: str, max_tokens: int) -> str:
        """
        Sends a prompt to the LLM and returns the generated text.
        Delegates to the configured LLM provider via the gateway.
        """
        logger.debug(f"LLM Prompting with: {user_prompt[:50]}...")

        response = self.gateway.generate(
            prompt=user_prompt, system_prompt=system_prompt, max_tokens=max_tokens
        )

        if response is None:
            raise ServiceError("LLM provider returned no response. Check logs.")

        logger.debug(f"LLM Response: {response[:50]}...")
        return response

    def get_llm_status(self) -> LLMProviderInfo:
        """
        Get the status of the LLM provider.
        """
        return self.gateway.get_provider_info()


_default_service = LLMService()


def prompt_llm(user_prompt: str, system_prompt: str, max_tokens: int) -> str:
    return _default_service.prompt_llm(user_prompt, system_prompt, max_tokens)


def get_llm_status() -> LLMProviderInfo:
    return _default_service.get_llm_status()
