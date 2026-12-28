from dataclasses import dataclass

from app.gateway.llm.llm_provider_settings import LLMProviderSettings


@dataclass(frozen=True)
class LLMProviderInfo:
    provider: str
    available: bool
    config: LLMProviderSettings
