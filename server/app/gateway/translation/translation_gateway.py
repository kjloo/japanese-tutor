from abc import ABC, abstractmethod


class TranslationGateway(ABC):
    @abstractmethod
    def translate(
        self, text: str, *, source_lang: str = "JA", target_lang: str = "EN"
    ) -> str:
        pass
