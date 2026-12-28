from app.gateway.llm.llm_gateway import LLMGateway
from app.gateway.llm.llm_message import LLMMessage
from app.gateway.llm.llm_provider_info import LLMProviderInfo
from app.gateway.llm.llm_provider_settings import LLMProviderSettings


class FakeLLMGateway(LLMGateway):
    def __init__(self, response: str | None = None):
        self.response = response
        self.calls: list[tuple[str, str, int]] = []
        self.chat_calls: list[tuple[list[LLMMessage], int]] = []

    def generate(self, prompt: str, system_prompt: str, max_tokens: int) -> str | None:
        self.calls.append((prompt, system_prompt, max_tokens))
        return self.response

    def chat(self, messages: list[LLMMessage], max_tokens: int) -> str | None:
        self.chat_calls.append((list(messages), max_tokens))
        return self.response

    def is_available(self) -> bool:
        return True

    def get_provider_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            "fake", self.is_available(), LLMProviderSettings(0.7, 2048, 30)
        )
