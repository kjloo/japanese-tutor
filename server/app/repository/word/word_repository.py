from abc import ABC, abstractmethod


class WordRepository(ABC):
    @abstractmethod
    def add_words(self, words: list[str]) -> list[str]:
        """Merge words into the ignore list and return the stored list."""

    @abstractmethod
    def get_words(self) -> list[str]:
        pass

    @abstractmethod
    def get_words_if_initialized(self) -> list[str] | None:
        """Return None before initialization and an empty list if cleared."""

    @abstractmethod
    def remove_word(self, word: str) -> list[str]:
        """Remove the word if present and return the remaining list."""
