from dataclasses import dataclass


@dataclass(frozen=True)
class LLMProviderSettings:
    temperature: float
    max_tokens: int
    timeout: int
