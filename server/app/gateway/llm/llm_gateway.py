from abc import ABC, abstractmethod

from app.gateway.llm.llm_message import LLMMessage
from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.module import llm_module

llm_provider = llm_module.llm_provider
llm_config = llm_module.llm_config


class LLMGateway(ABC):
    @abstractmethod
    def generate(self, prompt: str, system_prompt: str, max_tokens: int) -> str | None:
        pass

    @abstractmethod
    def chat(self, messages: list[LLMMessage], max_tokens: int) -> str | None:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass

    @abstractmethod
    def get_provider_info(self) -> LLMProviderInfo:
        pass


def _default_gateway() -> LLMGateway:
    from app.gateway.llm.configured_llm_gateway import ConfiguredLLMGateway
    from app.module.gateway_module import llm_gateway

    if (
        llm_provider is not llm_module.llm_provider
        or llm_config is not llm_module.llm_config
    ):
        return ConfiguredLLMGateway(llm_provider, llm_config)
    return llm_gateway


def generate(prompt: str, system_prompt: str, max_tokens: int) -> str | None:
    return _default_gateway().generate(prompt, system_prompt, max_tokens)


def chat(
    messages: list[dict[str, str]] | list[LLMMessage], max_tokens: int
) -> str | None:
    typed = [
        msg if isinstance(msg, LLMMessage) else LLMMessage(**msg) for msg in messages
    ]
    return _default_gateway().chat(typed, max_tokens)


def is_available() -> bool:
    return _default_gateway().is_available()


def get_provider_info() -> LLMProviderInfo:
    return _default_gateway().get_provider_info()
