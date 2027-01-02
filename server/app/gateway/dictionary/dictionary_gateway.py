from abc import ABC, abstractmethod

from app.model.short_def import ShortDef


class DictionaryGateway(ABC):
    @abstractmethod
    def lookup_short(self, word: str) -> ShortDef | None: ...

    @abstractmethod
    def lookup_senses(self, word: str) -> list[str] | None:
        """Return ordered distinct senses, or None if the word is absent."""

    @abstractmethod
    def lookup_parts_of_speech(self, word: str) -> list[str]: ...

    @abstractmethod
    def lookup_priority(self, word: str) -> int: ...
